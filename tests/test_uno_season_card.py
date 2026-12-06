"""
The uno theme's Episodes screen: a season card ahead of episode 1, and Resume/Restart for a part-watched episode.

The card (EpisodesWindow.createSeasonCardItem()) shows the season's art, title and summary, and only on the first page
of a season's episodes - a later page starts with the paging marker. It's not a paging marker itself. Its Play plays the
season's own pick (_seasonPick()): an in-progress episode first, else the first unwatched, else episode 1; the card
lands in focus for a season nothing of has been watched. A part-watched episode, or the card's pick, shows Resume and
Restart (318/319) in place of Play: Resume resumes without asking, Restart starts over. PM4K's themes keep their row.
"""

import os
import tempfile
from unittest import mock
from xml.etree import ElementTree

from kodienv import ENV

ENV.abort_requested = True
from plexnet import video  # noqa: E402

from lib.windows import episodes, kodigui  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface, make_engine  # noqa: E402


class Server(object):
    def getImageTranscodeURL(self, path, width, height, **extras):
        return 'img:' + str(path)


def ep(index, **attrib):
    attrib = dict(type='episode', title='Episode {0}'.format(index), index=str(index), parentIndex='1',
                  ratingKey=str(100 + index), duration='1800000', **dict((k, str(v)) for k, v in attrib.items()))
    return video.Episode(ElementTree.Element('Video', attrib), server=Server())


def season(viewed=0, leaves=3):
    return video.Season(ElementTree.Element('Directory', dict(
        type='season', title='Season 1', summary='Where it starts.', ratingKey='50', index='1', art='/art/50',
        leafCount=str(leaves), viewedLeafCount=str(viewed))), server=Server())


class Row(list):
    def replaceItems(self, items):
        self[:] = items

    def selectItem(self, pos):
        self.selected = pos

    def getSelectedItem(self):
        return self[getattr(self, 'selected', 0)]


def window(eps, viewed=0, uno=True):
    win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
    win.season = season(viewed=viewed, leaves=len(eps))
    win.show_ = mock.Mock(title='Lost', art=mock.Mock(asTranscodedImageURL=lambda *a, **k: 'show-art'))
    win.episode = None
    win.unoButtons = win.seasonCard = uno
    win._seasonCardPick = None
    win.setItemInfo = lambda data, mli: None
    # an episode's tile, plainly: these tests are about where the card goes
    win.createListItem = lambda e: kodigui.ManagedListItem(e.title, data_source=e)
    win.initialized = True
    win.season.episodes = lambda offset=None, limit=None: eps[offset or 0:(offset or 0) + limit] \
        if limit is not None else eps
    return win


class CardTest(KodiTestCase):
    def setUp(self):
        super(CardTest, self).setUp()
        ensure_plex_interface()

    def paginator(self, win, count):
        return episodes.EpisodesPaginator(Row(), parent_window=win, leaf_count=count)

    def test_the_first_page_starts_with_the_card(self):
        eps = [ep(i) for i in range(1, 4)]
        win = window(eps)
        paginator = self.paginator(win, 3)
        paginator.paginate()
        card = paginator.control[0]
        self.assertTrue(card.getProperty('is.season.card'))
        self.assertEqual(card.getProperty('title'), 'Season 1')
        self.assertEqual(card.getProperty('summary'), 'Where it starts.')
        self.assertEqual([m.dataSource for m in paginator.control[1:]], eps)
        # not a paging marker
        paginator.control.selectItem(0)
        self.assertFalse(paginator.boundaryHit)

    def test_a_later_page_has_no_card(self):
        eps = [ep(i) for i in range(1, 61)]
        paginator = self.paginator(window(eps), 60)
        paginator.offset = 30
        paginator._direction = 'right'
        paginator.populate(eps[30:40])
        self.assertTrue(paginator.control[0].getProperty('left.boundary'))
        self.assertFalse(any(m.getProperty('is.season.card') for m in paginator.control))

    def test_pm4ks_themes_have_none(self):
        eps = [ep(i) for i in range(1, 4)]
        paginator = self.paginator(window(eps, uno=False), 3)
        paginator.paginate()
        self.assertEqual([m.dataSource for m in paginator.control], eps)


class PickTest(KodiTestCase):
    def setUp(self):
        super(PickTest, self).setUp()
        ensure_plex_interface()

    def test_in_progress_first_then_first_unwatched_then_episode_one(self):
        eps = [ep(1, viewCount=1), ep(2), ep(3, viewOffset=60000)]
        self.assertIs(window(eps).seasonCardEpisode(), eps[2])
        eps = [ep(1, viewCount=1), ep(2), ep(3)]
        self.assertIs(window(eps).seasonCardEpisode(), eps[1])
        eps = [ep(1, viewCount=1), ep(2, viewCount=1)]
        self.assertIs(window(eps, viewed=2).seasonCardEpisode(), eps[0])

    def test_the_cards_buttons_follow_its_pick(self):
        eps = [ep(1, viewCount=1), ep(2, viewOffset=60000)]
        win = window(eps)
        props = {}
        win.setProperty = props.__setitem__
        win.getFocusId = lambda: 0
        card = win.createSeasonCardItem()
        win.applySeasonCardPlayState(card, win.seasonCardEpisode())
        self.assertTrue(card.getProperty('in.progress'))
        self.assertIn('left', card.getProperty('resume.timeleft'))
        self.assertEqual(props['play.episode'], 'S1E2')
        self.assertEqual(win.getPlayButtonID(card), episodes.EpisodesWindow.RESUME_BUTTON_ID)


class ButtonsTest(KodiTestCase):
    def setUp(self):
        super(ButtonsTest, self).setUp()
        ensure_plex_interface()

    def test_resume_and_restart_route(self):
        win = window([ep(1)])
        win.sidebarClicked = lambda control_id: False
        win.playButtonClicked = mock.Mock()
        win.onClick(episodes.EpisodesWindow.RESUME_BUTTON_ID)
        win.playButtonClicked.assert_called_with(resume_now=True)
        win.onClick(episodes.EpisodesWindow.RESTART_BUTTON_ID)
        win.playButtonClicked.assert_called_with(start_over=True)

    def test_play_or_resume_by_progress_and_theme(self):
        mli = kodigui.ManagedListItem('')
        mli.setBoolProperty('in.progress', True)
        self.assertEqual(window([]).getPlayButtonID(mli), episodes.EpisodesWindow.RESUME_BUTTON_ID)
        self.assertEqual(window([], uno=False).getPlayButtonID(mli), episodes.EpisodesWindow.PLAY_BUTTON_ID)
        mli.setBoolProperty('in.progress', False)
        self.assertEqual(window([]).getPlayButtonID(mli), episodes.EpisodesWindow.PLAY_BUTTON_ID)


class PlayTest(KodiTestCase):
    def setUp(self):
        super(PlayTest, self).setUp()
        ensure_plex_interface()

    def played(self, eps, card=True, **kwargs):
        win = window(eps)
        row = Row([win.createSeasonCardItem()] + [kodigui.ManagedListItem(e.title, data_source=e) for e in eps])
        row.selected = 0 if card else 1
        win.episodeListControl = row
        win._returnRefreshFailed = False
        win.playBtnClicked = False
        win.currentItemLoaded = True
        win.tasks = []
        win.useBGM = False
        win.invalidatePlaybackReturn = lambda **kw: None
        win.snapshotWatchlistPlayback = lambda items: None
        win.processCommand = lambda command: None
        win.show_.all.return_value = [eps[0]]
        win.show_.getServer.return_value = None
        for e in eps:
            e.available = lambda: True
        with mock.patch.object(episodes.videoplayer, 'play') as play, \
                mock.patch.object(episodes.util, 'getSetting', return_value=False):
            win.episodeListClicked(**kwargs)
        return play.call_args[1] if play.called else None

    def test_the_card_resumes_its_pick_without_asking(self):
        eps = [ep(1, viewOffset=60000)]
        call = self.played(eps)
        self.assertIs(call['video'], eps[0])
        self.assertTrue(call['resume'])

    def test_restart_starts_over(self):
        eps = [ep(1, viewOffset=60000)]
        self.assertFalse(self.played(eps, card=False, start_over=True)['resume'])

    def test_an_untouched_season_lands_on_the_card(self):
        win = window([ep(1), ep(2)], viewed=0)
        win.episodesPaginator = mock.Mock()
        win.episodeListControl = Row([win.createSeasonCardItem()])
        win.cameFrom = None
        win.closing = False
        win.selectEpisode()
        self.assertEqual(win.episodeListControl.selected, 0)


class CardMenuTest(KodiTestCase):
    def setUp(self):
        super(CardMenuTest, self).setUp()
        ensure_plex_interface()

    def menu(self, choice):
        win = window([ep(1)])
        win.season.refresh = mock.Mock()
        win.show_.getLibrarySectionTitle.return_value = 'TV'
        win.episodeListControl = Row([win.createSeasonCardItem()])
        win.updateItems = mock.Mock()
        offered = []

        def showDropdown(options, *args, **kwargs):
            offered.extend(o['key'] for o in options if o)
            return {'key': choice}
        with mock.patch.object(episodes.dropdown, 'showDropdown', side_effect=showDropdown), \
                mock.patch.object(episodes.plexapp, 'ACCOUNT', mock.Mock(isAdmin=True)), \
                mock.patch.object(episodes.util, 'getSetting', return_value=''):
            win.optionsButtonClicked()
        return win, offered

    def test_the_cards_menu_is_the_seasons(self):
        win, offered = self.menu('refresh')
        self.assertIn('refresh', offered)
        self.assertNotIn('delete', offered)
        self.assertNotIn('mark_watched', offered)
        win.season.refresh.assert_called_once_with()
        win.updateItems.assert_called_once_with(None)


class PlayFocusTest(KodiTestCase):
    def test_the_list_when_play_never_shows(self):
        win = window([ep(1)])
        win.closing = False
        win.fromWatchlist = False
        win.currentItemLoaded = True
        win.hadUserInteraction = False
        win.episodeListControl = Row([kodigui.ManagedListItem('')])
        win.getFocusId = lambda: 0
        win.setCondFocusId = mock.Mock()
        with mock.patch.object(episodes.kodigui, 'waitForVisibility'), \
                mock.patch.object(episodes.xbmc, 'getCondVisibility', return_value=False):
            win.selectPlayButton()
        win.setCondFocusId.assert_called_once_with(episodes.EpisodesWindow.EPISODE_LIST_ID)


class TemplateTest(KodiTestCase):
    def test_the_uno_row_has_resume_and_restart(self):
        engine = make_engine(tempfile.mkdtemp(prefix='um4k-card-'))
        engine.apply('uno', lambda at, steps, message: None)
        with open(os.path.join(engine.target_dir, 'script-plex-episodes.xml'), 'r', encoding='utf-8') as fp:
            root = ElementTree.fromstring(fp.read())
        ids = set(c.get('id') for c in root.iter('control'))
        self.assertTrue({'318', '319', '301', '306'} <= ids)
        self.assertIn('305', ids)
        self.assertIn('is.season.card', root.find(".//control[@id='305']/visible").text)
        self.assertNotIn('307', ids)
