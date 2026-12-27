"""
The Modern (2027) theme's Episodes screen: a season's list holds its episodes only, and its button row has Resume and Restart in
place of Play for a part-watched episode, then Shuffle - the whole season - on every episode. Resume resumes without
asking, Restart starts over. PM4K's themes keep their row.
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


def window(eps, viewed=0, modern2027=True):
    win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
    win.season = season(viewed=viewed, leaves=len(eps))
    win.show_ = mock.Mock(title='Lost', art=mock.Mock(asTranscodedImageURL=lambda *a, **k: 'show-art'))
    win.episode = None
    win.modern2027Buttons = modern2027
    win.setItemInfo = lambda data, mli: None
    # an episode's tile, plainly: these tests are about what the list holds
    win.createListItem = lambda e: kodigui.ManagedListItem(e.title, data_source=e)
    win.initialized = True
    win.season.episodes = lambda offset=None, limit=None: eps[offset or 0:(offset or 0) + limit] \
        if limit is not None else eps
    return win


class ListTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def opened(self, eps, modern2027):
        """An EpisodesWindow as __init__ makes it for the theme, its season's paging in place of Plex."""
        source = window(eps)

        def reset(win, episode, season=None, show=None):
            win.episode, win.season, win.show_ = episode, source.season, source.show_

        inits = [mock.patch.object(base, '__init__', lambda self, *a, **k: None)
                 for base in episodes.EpisodesWindow.__mro__[1:] if '__init__' in vars(base) and base is not object]
        with mock.patch.object(episodes.EpisodesWindow, 'reset', reset), \
                mock.patch.object(episodes.kodigui, 'themeShipsTemplates', return_value=modern2027):
            for patcher in inits:
                patcher.start()
            try:
                win = episodes.EpisodesWindow()
            finally:
                for patcher in inits:
                    patcher.stop()
        win.setItemInfo = source.setItemInfo
        win.createListItem = source.createListItem
        win.initialized = True
        return win

    def test_a_season_lists_its_episodes_only(self):
        for modern2027 in (True, False):
            with self.subTest(modern2027=modern2027):
                eps = [ep(i) for i in range(1, 4)]
                paginator = episodes.EpisodesPaginator(Row(), parent_window=self.opened(eps, modern2027), leaf_count=3)
                paginator.paginate()
                self.assertEqual([m.dataSource for m in paginator.control], eps)


class ButtonsTest(KodiTestCase):
    def setUp(self):
        super(ButtonsTest, self).setUp()
        ensure_plex_interface()

    def test_resume_restart_and_shuffle_route(self):
        win = window([ep(1)])
        win.sidebarClicked = lambda control_id: False
        win.playButtonClicked = mock.Mock()
        win.onClick(episodes.EpisodesWindow.RESUME_BUTTON_ID)
        win.playButtonClicked.assert_called_with(resume_now=True)
        win.onClick(episodes.EpisodesWindow.RESTART_BUTTON_ID)
        win.playButtonClicked.assert_called_with(start_over=True)
        win.onClick(episodes.EpisodesWindow.SHUFFLE_BUTTON_ID)
        win.playButtonClicked.assert_called_with(shuffle=True)

    def test_play_or_resume_by_progress_and_theme(self):
        mli = kodigui.ManagedListItem('')
        mli.setBoolProperty('in.progress', True)
        self.assertEqual(window([]).getPlayButtonID(mli), episodes.EpisodesWindow.RESUME_BUTTON_ID)
        self.assertEqual(window([], modern2027=False).getPlayButtonID(mli), episodes.EpisodesWindow.PLAY_BUTTON_ID)
        mli.setBoolProperty('in.progress', False)
        self.assertEqual(window([]).getPlayButtonID(mli), episodes.EpisodesWindow.PLAY_BUTTON_ID)


class PlayTest(KodiTestCase):
    def setUp(self):
        super(PlayTest, self).setUp()
        ensure_plex_interface()

    def played(self, eps, **kwargs):
        win = window(eps)
        win.episodeListControl = Row([kodigui.ManagedListItem(e.title, data_source=e) for e in eps])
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

    def test_resume_resumes_without_asking(self):
        eps = [ep(1, viewOffset=60000)]
        call = self.played(eps, resume_now=True)
        self.assertIs(call['video'], eps[0])
        self.assertTrue(call['resume'])

    def test_restart_starts_over(self):
        eps = [ep(1, viewOffset=60000)]
        self.assertFalse(self.played(eps, start_over=True)['resume'])


class PlayFocusTest(KodiTestCase):
    def test_the_list_when_play_never_shows(self):
        win = window([ep(1)], modern2027=False)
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
    def setUp(self):
        super().setUp()
        engine = make_engine(tempfile.mkdtemp(prefix='um4k-episodes-'))
        engine.apply('modern-2027', lambda at, steps, message: None)
        with open(os.path.join(engine.target_dir, 'script-plex-episodes.xml'), 'r', encoding='utf-8') as fp:
            self.xml = fp.read()
        self.root = ElementTree.fromstring(self.xml)

    def test_the_modern2027_row_has_resume_and_restart(self):
        ids = set(c.get('id') for c in self.root.iter('control'))
        self.assertTrue({'318', '319', '301', '306'} <= ids)
        # Media settings (305) on an episode, not on a paging marker; no separate Settings (307)
        self.assertIn('305', ids)
        self.assertIn('is.boundary', self.root.find(".//control[@id='305']/visible").text)
        self.assertNotIn('307', ids)

    def test_shuffle_follows_play_on_every_episode(self):
        row = next(c for c in self.root.iter('control') if c.get('id') == '300')
        ids = [c.get('id') for c in row if c.tag == 'control']
        self.assertEqual(ids[ids.index('3190') + 1:ids.index('3190') + 3], ['302', '3020'])
        shuffle = row[ids.index('302')]
        self.assertIsNone(shuffle.find('visible'))

    def test_no_season_card(self):
        self.assertNotIn('is.season.card', self.xml)
