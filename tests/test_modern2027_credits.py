"""
Cast & Crew under the Modern (2027) theme (credits.py, RolesMixin.fillCreditsRow(), see_more.CreditsGridWindow): a film's or
show's row comes from Discover's credits for its plex:// guid - the whole cast, then the whole crew; the server keeps a
short list - its first 20, up to two directors first while show_directors is on, then a "See more" tile that opens
every credit in a grid, Cast or Crew. The server's own list stands in when Discover can't be had (an unmatched item, a
Silo or Jellyfin item, no answer), and PM4K's themes keep the server's list as it was.
"""

from types import SimpleNamespace
from unittest import mock
from xml.etree import ElementTree

from kodienv import ENV

ENV.abort_requested = True
from plexnet import media, video  # noqa: E402

from lib.windows import credits, kodigui, opener, preplay, see_more  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402

GUID = 'plex://movie/5d776826'


class Server(object):
    def getImageTranscodeURL(self, path, width, height, **extras):
        return ''


SERVER = Server()


def discoverAnswer(cast, crew, directors=0):
    root = ElementTree.Element('MediaContainer')
    group = ElementTree.SubElement(root, 'CreditGroup', title='Cast', type='actor')
    for i in range(cast):
        ElementTree.SubElement(group, 'Role', id='a{0}'.format(i), tag='Actor {0}'.format(i), role='Part {0}'.format(i))
    group = ElementTree.SubElement(root, 'CreditGroup', title='Crew', type='other')
    for i in range(crew):
        job = 'Director' if i < directors else 'Gaffer'
        ElementTree.SubElement(group, 'Role', id='c{0}'.format(i), tag='Crew {0}'.format(i), role=job)
    return root


def film(guid=GUID, roles=1, directors=1):
    elem = ElementTree.Element('Video', type='movie', ratingKey='5', title='Gravity', guid=guid)
    for i in range(roles):
        ElementTree.SubElement(elem, 'Role', tag='Local actor {0}'.format(i), id='l{0}'.format(i))
    for i in range(directors):
        ElementTree.SubElement(elem, 'Director', tag='Local director {0}'.format(i), id='d{0}'.format(i))
    return video.Movie(elem, server=SERVER)


class Row(list):
    def reset(self):
        del self[:]

    def addItems(self, items):
        self.extend(items)


class CreditsTest(KodiTestCase):
    def setUp(self):
        super(CreditsTest, self).setUp()
        ensure_plex_interface()
        credits._cache.clear()
        self.discover = mock.Mock()
        manager = mock.Mock(getDiscoverServer=lambda: self.discover)
        patches = [mock.patch.object(credits.pnUtil, 'SERVERMANAGER', manager),
                   mock.patch.object(credits.plexapp, 'ACCOUNT', SimpleNamespace(authToken='not-a-real-token')),
                   mock.patch.object(credits.pnUtil, 'LOCAL_MODE', False)]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def test_discovers_whole_list_directors_first(self):
        self.discover.query.return_value = discoverAnswer(cast=30, crew=5, directors=3)
        found = credits.forItem(film())
        self.assertEqual((len(found.cast), len(found.crew), found.total), (30, 5, 35))
        row = found.row(directors_first=True)
        self.assertEqual(len(row), credits.ROW_MAX)
        self.assertEqual([r.tag for r in row[:3]], ['Crew 0', 'Crew 1', 'Actor 0'])
        self.assertEqual(self.discover.query.call_args[0][0], '/library/metadata/5d776826/credits')
        # a credit opens its person by Discover's id, the server's tagKey
        self.assertEqual(row[2].tagKey, 'a0')

    def test_without_directors_first_the_cast_leads(self):
        self.discover.query.return_value = discoverAnswer(cast=2, crew=1, directors=1)
        self.assertEqual([r.tag for r in credits.forItem(film()).row(directors_first=False)],
                         ['Actor 0', 'Actor 1', 'Crew 0'])

    def test_asked_once_per_title(self):
        self.discover.query.return_value = discoverAnswer(cast=3, crew=0)
        item = film()
        credits.forItem(item)
        credits.forItem(item)
        self.assertEqual(self.discover.query.call_count, 1)
        self.assertEqual(len(credits.cachedForItem(item).cast), 3)

    def test_the_servers_list_when_discover_cant_be_had(self):
        for answer in (None, Exception('no answer')):
            credits._cache.clear()
            self.discover.query.side_effect = [answer] if not isinstance(answer, Exception) else answer
            found = credits.forItem(film(roles=2, directors=1))
            self.assertEqual(found.source, 'server')
            self.assertEqual([r.tag for r in found.cast], ['Local actor 0', 'Local actor 1'])

    def test_an_item_without_a_plex_guid_never_asks(self):
        found = credits.forItem(film(guid='silo://movie/7'))
        self.discover.query.assert_not_called()
        self.assertEqual(found.source, 'server')


class Host(object):
    """A film or show screen as the row's fill sees it."""
    ROLES_DIM = (10, 10)

    def __init__(self, item):
        self.item = item
        self.rolesListControl = Row()
        self.openWindow = mock.Mock()
        self.processCommand = mock.Mock()

    def creditsItem(self):
        return self.item


for name in ('fillCreditsRow', 'seeMoreCredits', 'roleClicked'):
    setattr(Host, name, getattr(preplay.PrePlayWindow, name))


class RowTest(KodiTestCase):
    def setUp(self):
        super(RowTest, self).setUp()
        ensure_plex_interface()
        credits._cache.clear()

    def test_twenty_then_see_more_which_opens_the_grid(self):
        item = film()
        many = credits.Credits([media.Role(ElementTree.Element('Role', tag='A{0}'.format(i)), server=SERVER)
                                for i in range(25)], [], [], 'discover')
        host = Host(item)
        with mock.patch.object(credits, 'forItem', return_value=many):
            self.assertTrue(host.fillCreditsRow())
        self.assertEqual(len(host.rolesListControl), 21)
        more = host.rolesListControl[-1]
        self.assertTrue(more.getProperty('is.more'))
        host.rolesListControl.getSelectedItem = lambda: more
        host.roleClicked()
        (cls,), kwargs = host.openWindow.call_args
        self.assertIs(cls, see_more.CreditsGridWindow)
        self.assertIs(kwargs['item'], item)

    def test_pm4ks_themes_keep_the_servers_list(self):
        win = preplay.PrePlayWindow.__new__(preplay.PrePlayWindow)
        win.video = film(roles=2, directors=1)
        win.rolesListControl = Row()
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=False), \
                mock.patch.object(credits, 'forItem') as forItem:
            win.fillRoles()
        forItem.assert_not_called()
        self.assertEqual([mli.getLabel() for mli in win.rolesListControl],
                         ['Local director 0', 'Local actor 0', 'Local actor 1'])


class GridTest(KodiTestCase):
    def setUp(self):
        super(GridTest, self).setUp()
        ensure_plex_interface()

    def grid(self, cast, crew):
        item = film()
        win = see_more.CreditsGridWindow.__new__(see_more.CreditsGridWindow)
        props = {}
        win.setProperty = props.__setitem__
        win.setBoolProperty = lambda key, value: props.__setitem__(key, value and '1' or '')
        win.props = props
        win.item = item
        win.group = 0
        win._groups = []
        win.groupItems = []
        win.gridControl = mock.MagicMock()
        win.setFocusId = mock.Mock()
        win.updateBackgroundFrom = mock.Mock()
        def roles(n, kind):
            return [media.Role(ElementTree.Element('Role', tag='{0}{1}'.format(kind, i)), server=SERVER)
                    for i in range(n)]
        found = credits.Credits(roles(cast, 'A'), roles(crew, 'C'), [], 'discover')
        with mock.patch.object(credits, 'cachedForItem', return_value=found):
            win.setup()
        return win

    def test_cast_and_crew_buttons_the_shown_one_marked(self):
        win = self.grid(cast=9, crew=4)
        self.assertEqual(win.props['grid.title'], 'Gravity')
        self.assertEqual(win.props['grid.groups'], '1')
        self.assertIn('Cast (9)', win.props['group.0.label'])
        self.assertIn('[COLOR', win.props['group.0.label'])
        self.assertEqual(win.props['group.1.label'], 'Crew (4)')
        self.assertEqual(len(win.groupItems), 9)
        win.showGroup(1)
        self.assertEqual(len(win.groupItems), 4)
        self.assertIn('[COLOR', win.props['group.1.label'])

    def test_no_crew_no_crew_button(self):
        win = self.grid(cast=3, crew=0)
        self.assertEqual(win.props['group.1.label'], '')


class TemplateTest(KodiTestCase):
    def test_the_modern2027_theme_writes_the_credits_grid(self):
        import os
        import tempfile
        from .base import make_engine
        engine = make_engine(tempfile.mkdtemp(prefix='um4k-credits-'))
        engine.apply('modern-2027', lambda at, steps, message: None)
        path = os.path.join(engine.target_dir, see_more.CreditsGridWindow.xmlFile)
        with open(path, 'r', encoding='utf-8') as fp:
            window = ElementTree.fromstring(fp.read())
        grid = [c for c in window.iter('control') if c.get('id') == str(see_more.CreditsGridWindow.GRID_ID)]
        self.assertEqual(len(grid), 1)
        self.assertEqual([c.get('id') for c in window.iter('control') if c.get('id') in ('911', '912')], ['911', '912'])


class OpenerTest(KodiTestCase):
    def test_a_writer_or_producer_opens_as_a_person(self):
        for cls in (media.Writer, media.Producer):
            person = cls(ElementTree.Element(cls.TYPE, tag='Someone'), server=SERVER)
            with mock.patch.object(opener, 'actorClicked', return_value=None) as actorClicked:
                opener.open(person)
            actorClicked.assert_called_once()
