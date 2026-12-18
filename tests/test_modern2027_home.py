"""
Home in the Modern (2027) theme (themes/modern-2027/script-plex-home.xml.tpl): the sidebar rail in place of the header row, PM4K's tiles,
and the hero - the focused hub item's title or logo, meta row and summary over its art. Home finds out which it has
from its template (a rail, a hero); PM4K's own Home template has neither and keeps its behaviour.
"""

import copy
import datetime
import tempfile
import threading
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest import mock

import xbmcgui
from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402
from lib.util import T  # noqa: E402
from lib.windows import home, kodigui  # noqa: E402

from .base import KodiTestCase, make_engine  # noqa: E402


class V(str):
    """A plexnet attribute value."""
    def asInt(self):
        return int(self or 0)

    def asBool(self):
        return self not in ('', '0')

    def asDatetime(self, fmt):
        return datetime.datetime.strptime(self, '%Y-%m-%d').strftime(fmt)


class Item(SimpleNamespace):
    """A hub item: what plexnet's objects answer, attribute or get()."""
    defaultThumb = SimpleNamespace(asTranscodedImageURL=lambda w, h, **kw: 'thumb://{0}x{1}'.format(w, h))

    def get(self, key, default=None):
        return getattr(self, key, default)


class Act(int):
    def getId(self):
        return int(self)


def window(hero=True, rail=True):
    win = home.HomeWindow.__new__(home.HomeWindow)
    win.props = {}
    win.setProperty = lambda key, value: win.props.__setitem__(key, value)
    win.getProperty = lambda key: win.props.get(key, '')
    win.hasHero = hero
    win.hasRail = rail
    win._noSpoilers = 'off'
    win.noTitles = win.noSummaries = False
    win._heroLogoLock = threading.Lock()
    win._heroLogoItem = win._heroLogoRequest = win._heroLogoThread = None
    return win


def movie(**kw):
    values = dict(type='movie', title='Heat', year=V('1995'), duration=V('10200000'), summary='A heist.',
                  contentRating='US/R', viewOffset=V('0'), editionTitle=None, studio='Warner Bros.')
    values.update(kw)
    return Item(**values)


def episode(**kw):
    values = dict(type='episode', title='Pilot', grandparentTitle='Lost', parentIndex=V('1'), index=V('2'),
                  originallyAvailableAt=V('2026-09-01'), duration=V('2580000'), summary='A crash.', viewOffset=V('0'),
                  isWatched=False, isFullyWatched=False, isPlayed=False,
                  contentRating=None)
    values.update(kw)
    return Item(**values)


@mock.patch.object(util, 'clearLogoFrom', lambda item, w, h, **kwargs: 'logo://{0}x{1}'.format(w, h))
class HeroTest(KodiTestCase):
    def test_a_film(self):
        win = window()
        win.setHeroInfo(movie(viewOffset=V('600000'), remainingTimeString='2h 40m'))
        p = win.props
        self.assertEqual((p['title'], p['hero.type'], p['hero.subtitle'], p['hero.small_logo']),
                         ('Heat', 'movie', '', ''))
        self.assertEqual((p['date'], p['content.rating'], p['episode.code']), ('1995', 'R', ''))
        self.assertEqual(p['duration'], util.durationToShortText(10200000, noSpaces=True))
        self.assertEqual(p['remainingTime'], T(33615, '{time} left').format(time='2h 40m'))
        self.assertEqual(p['summary'], 'A heist.')
        self.assertEqual(p['clear.logo'], 'logo://{0}x{1}'.format(*home.HomeWindow.CLEAR_LOGO_DIM))
        self.assertEqual((p['genres.short'], p['unavailable'], p['no_hero_art']), ('', '', ''))

    def test_an_episode_shows_its_show_and_code(self):
        win = window()
        win.setHeroInfo(episode())
        p = win.props
        self.assertEqual((p['title'], p['hero.subtitle'], p['hero.small_logo']), ('Lost', 'Pilot', '1'))
        self.assertEqual((p['episode.code'], p['date']), ('S1 E2', '1 Sep 2026'))
        self.assertEqual(p['clear.logo'], 'logo://{0}x{1}'.format(*home.HomeWindow.CLEAR_LOGO_DIM_EPISODE))

    def test_an_unwatched_episode_keeps_its_spoilers_hidden(self):
        win = window()
        win._noSpoilers = 'unwatched'
        win.noTitles = win.noSummaries = True
        win.setHeroInfo(episode())
        self.assertEqual((win.props['hero.subtitle'], win.props['summary']), (T(33008, '[Spoilers removed]'),) * 2)
        win.setHeroInfo(episode(isWatched=True))
        self.assertEqual((win.props['hero.subtitle'], win.props['summary']), ('Pilot', 'A crash.'))

    def test_a_season_album_and_playlist(self):
        win = window()
        win.setHeroInfo(Item(type='season', title='Season 2', parentTitle='Lost', year=V('2005')))
        self.assertEqual((win.props['title'], win.props['hero.subtitle'], win.props['date']), ('Lost', 'Season 2', ''))
        win.setHeroInfo(Item(type='album', title='Moon Safari', parentTitle='Air',
                             originallyAvailableAt=V('1998-01-01')))
        self.assertEqual((win.props['title'], win.props['hero.subtitle'], win.props['date']),
                         ('Moon Safari', 'Air', '1998'))
        win.setHeroInfo(Item(type='playlist', title='Road trip', playlistType='audio', leafCount=V('12'),
                             duration=V('3900000')))
        self.assertEqual((win.props['hero.subtitle'], win.props['duration'], win.props['hero.no_art']),
                         (u'{0} \u2022 1h 5m'.format(T(35073, '{} tracks').format(12)), '', '1'))

    def test_only_what_changed_is_written(self):
        win = window()
        writes = []
        win.setProperty = lambda key, value: (writes.append(key), win.props.__setitem__(key, value))
        win.setHeroInfo(movie())
        self.assertIn('summary', writes)
        del writes[:]
        win.setHeroInfo(movie(title='Ronin', year=V('1998')))
        self.assertEqual(writes, ['title', 'date', 'no_hero_art'])

    def test_a_long_summary_is_cut_to_the_box(self):
        win = window()
        win.setHeroInfo(movie(summary='word ' * 200))
        summary = win.props['summary']
        self.assertTrue(summary.endswith(u'\u2026'))
        self.assertLessEqual(len(summary), util.SUMMARY_BOX_CHARS + 1)

    def test_the_summary_is_cut_to_three_lines_of_one_paragraph(self):
        # The hero's box shows three lines and doesn't scroll: a longer text would sit cut off mid-sentence, and a
        # paragraph break would spend the rest of its line.
        win = window()
        win.setHeroInfo(movie(summary=('word ' * 30) + '\n\n' + ('more ' * 60)))
        summary = win.props['summary']
        self.assertNotIn('\n', summary)
        self.assertTrue(summary.endswith(u'\u2026'))
        self.assertLessEqual(len(summary), home.HomeWindow.HERO_SUMMARY_CHARS + 1)

    def test_the_background_update_feeds_the_hero_only_with_one(self):
        for hero in (True, False):
            win = window(hero=hero)
            win.setHeroInfo = mock.Mock()
            with self.subTest(hero=hero), mock.patch.object(kodigui.BaseWindow, 'updateBackgroundFrom') as base:
                item = movie()
                win.updateBackgroundFrom(item)
                base.assert_called_once_with(item)
                self.assertEqual(win.setHeroInfo.call_count, int(hero))


class HeroLogoScrollTest(KodiTestCase):
    def test_uncached_logo_loads_without_delaying_the_title_or_overwriting_the_next_item(self):
        from lib.data_cache import dcm

        from .test_clear_logo import FakeLogo, png

        win = window()
        win._shuttingDown = win._closing = False
        film = movie(clearLogo=FakeLogo('/logo/1'))
        cache = {}

        def finish_after_focus_moves(*args, **kwargs):
            win.setHeroInfo(movie(title='Next'))
            return SimpleNamespace(content=png(64, 16))

        with mock.patch.object(util, 'getSetting', return_value=True), \
                mock.patch.object(dcm, 'getCacheData', side_effect=lambda _, key, **kw: cache.get(key)), \
                mock.patch.object(dcm, 'setCacheData', side_effect=lambda _, key, ratio, **kw: cache.update({key: ratio})), \
                mock.patch.object(util.requests, 'get', side_effect=finish_after_focus_moves) as get, \
                mock.patch.object(home.threading, 'Thread') as thread:
            win.setHeroInfo(film)
            self.assertEqual(('Heat', ''), (win.props['title'], win.props['clear.logo']))
            get.assert_not_called()

            win.setHeroInfo(film)
            thread.return_value.start.assert_called_once()
            thread.call_args.kwargs['target']()
            self.assertEqual(('Next', ''), (win.props['title'], win.props['clear.logo']))

            win.setHeroInfo(film)
            self.assertIn('/photo/:/transcode?', win.props['clear.logo'])
            get.assert_called_once()
            thread.return_value.start.assert_called_once()


class SidebarScrollTest(KodiTestCase):
    def test_pending_hubs_do_not_delay_sidebar_input(self):
        win = window()
        win._shuttingDown = win._closing = False
        win.tasks = [home.backgroundthread.Task()]
        win.sectionChangeThread = None
        win._sectionChangeLock = threading.Lock()
        win.showBusy = mock.Mock()
        with mock.patch.object(home.threading, 'Thread') as thread, \
                mock.patch.object(util.MONITOR, 'waitFor') as wait:
            win.sectionChanged()
        wait.assert_not_called()
        thread.return_value.start.assert_called_once()

    def test_a_second_move_restarts_the_debounce_and_opens_only_the_latest_section(self):
        win = window()
        win._shuttingDown = win._closing = False
        win.tasks = []
        win.sectionChangeThread = None
        win._sectionChangeLock = threading.Lock()
        win.lastSection = 'Home'
        win.sectionList = mock.Mock()
        win.sectionList.getSelectedItem.return_value = SimpleNamespace(dataSource='Movies')
        win._sectionReallyChanged = mock.Mock()
        clock = [10.0]

        def wait():
            clock[0] = round(clock[0] + 0.1, 1)
            if clock[0] == 10.3:
                win.sectionList.getSelectedItem.return_value = SimpleNamespace(dataSource='Shows')
                win.sectionChanged()
            if clock[0] < 10.8:
                win._sectionReallyChanged.assert_not_called()
            return False

        with mock.patch.object(home.threading, 'Thread') as thread, \
                mock.patch.object(home.time, 'monotonic', side_effect=lambda: clock[0]), \
                mock.patch.object(util.MONITOR, 'waitFor', side_effect=wait):
            win.sectionChanged()
            thread.call_args.kwargs['target']()

        thread.return_value.start.assert_called_once()
        win._sectionReallyChanged.assert_called_once_with('Shows')


class TileTest(KodiTestCase):
    def test_modern2027_tile_properties(self):
        win = window()
        self.assertEqual(win.createEpisodeListItem(episode(), wide=True).getProperty('episode.number'), 'E2')
        photo = Item(type='photo', title='Beach', originallyAvailableAt=V('2026-07-04'))
        self.assertEqual(win.createPhotoListItem(photo).getProperty('is.photo'), '1')
        folder = Item(type='photodirectory', title='2026')
        self.assertEqual(win.createPhotoListItem(folder).getProperty('is.photo'), '')
        end = win.createHubEndItem()
        self.assertEqual((end.getProperty('is.end'), end.getProperty('is.more')), ('1', '1'))


class RailTest(KodiTestCase):
    def sections(self, win):
        movies = SimpleNamespace(key='1', title='Movies', type='movie')
        win.sectionList = [kodigui.ManagedListItem(s.title, data_source=s) for s in (home.home_section, movies)]
        return movies

    def test_the_shown_section_is_marked_active(self):
        win = window()
        movies = self.sections(win)
        win.markActiveSection(movies)
        self.assertEqual([m.getProperty('is.active') for m in win.sectionList], ['', '1'])
        win.markActiveSection(home.home_section)
        self.assertEqual([m.getProperty('is.active') for m in win.sectionList], ['1', ''])

    def focus(self, win, control_id):
        win._goRootHoldUntil = 0
        win.movingSection = None
        win.changingServer = win._checkingForExit = win._shuttingDown = False
        win.hubFocusIndexes = tuple(range(8))
        win.checkSectionItem = mock.Mock()
        win.onFocus(control_id)

    def test_focus_is_told_to_the_rail_rows(self):
        win = window()
        for control_id, expected in ((101, 'list'), (202, 'other'), (203, 'other'), (400, '')):
            self.focus(win, control_id)
            self.assertEqual(util.getGlobalProperty('sidebar_focus'), expected)

    def test_a_home_without_the_rail_leaves_it_alone(self):
        util.setGlobalProperty('sidebar_focus', 'kept')
        self.focus(window(rail=False), 101)
        self.assertEqual(util.getGlobalProperty('sidebar_focus'), 'kept')

    def test_the_header_row_hops_are_off_on_the_rail(self):
        for rail in (True, False):
            win = window(rail=rail)
            win._ignoreInput = win._shuttingDown = win._skipNextAction = False
            win._goRootHoldUntil = 0
            win.lastFocusID = win.SERVER_BUTTON_ID
            win.getFocusId = lambda: win.SERVER_BUTTON_ID
            win.setFocusId = mock.Mock()
            with self.subTest(rail=rail), mock.patch.object(kodigui.BaseWindow, 'onAction'):
                win.onAction(Act(xbmcgui.ACTION_MOVE_RIGHT))
                hopped = mock.call(win.USER_BUTTON_ID) in win.setFocusId.call_args_list
                self.assertEqual(hopped, not rail)


class TemplateTest(KodiTestCase):
    """What Home's probes (onFirstInit()) find in each theme's template."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from lib.templating.context import TEMPLATE_CONTEXTS
        from lib.templating.core import prepare_template_data

        engine = make_engine(tempfile.mkdtemp(prefix='um4k-home-'))

        def render(theme, dirs):
            engine.prepare_loader([engine.custom_template_dir] + dirs + [engine.template_dir])
            data = prepare_template_data(theme, copy.deepcopy(TEMPLATE_CONTEXTS))
            return ET.fromstring(engine.compile('script-plex-home.xml.tpl', data))

        cls.modern2027 = render('modern-2027', [engine.theme_dir('modern-2027')])
        cls.pm4k = render('modern-colored', [])

    @staticmethod
    def control(root, control_id):
        return root.find(".//control[@id='{0}']".format(control_id))

    def test_the_modern2027_home_has_the_rail_and_the_hero(self):
        self.assertIsNotNone(self.control(self.modern2027, 9000))
        self.assertIsNotNone(self.control(self.modern2027, home.HomeWindow.HERO_GROUP_ID))
        header = self.control(self.modern2027, home.HomeWindow.OPTIONS_GROUP_ID)
        for control_id in (home.HomeWindow.SECTION_LIST_ID, home.HomeWindow.SERVER_BUTTON_ID,
                           home.HomeWindow.USER_BUTTON_ID, home.HomeWindow.SEARCH_BUTTON_ID):
            self.assertIsNotNone(self.control(header, control_id), control_id)

    def test_nothing_in_the_hero_moves_by_itself(self):
        # A textbox that autoscrolls, or a label that scrolls its overflow, redraws the screen every frame for as long
        # as Home sits still on an item with a long text.
        hero = self.control(self.modern2027, home.HomeWindow.HERO_GROUP_ID)
        self.assertEqual([c.get('type') for c in hero.iter('control') if c.find('autoscroll') is not None], [])
        self.assertEqual([c.findtext('label') for c in hero.iter('control')
                          if (c.findtext('scroll') or '').strip().lower() == 'true'], [])

    def test_pm4ks_home_has_neither(self):
        self.assertIsNone(self.control(self.pm4k, 9000))
        self.assertIsNone(self.control(self.pm4k, home.HomeWindow.HERO_GROUP_ID))

    def test_each_rows_slide_counts_a_visible_row_above_the_focused_one(self):
        rows = self.control(self.modern2027, 50)
        conditions = [a.get('condition') for a in rows.findall('animation')
                      if 'hub.focus' in (a.get('condition') or '')]
        self.assertEqual(conditions, ['Integer.IsGreater(Window.Property(hub.focus),{0}) + Control.IsVisible({1})'
                                      .format(i, 500 + i) for i in range(len(conditions))])
        self.assertEqual(len(conditions), len([c for c in rows if c.tag == 'control']) - 1)
