"""
What the Modern (2027) theme's OSD shows of the video (lib/windows/seekdialog_modern2027.py): its two title lines (a film's title over
its year and runtime, an episode's over its S/E, show and runtime, the show's name in place of a hidden episode
title), the chapters row (a file's chapters, or ones made from its intro and credits markers, never within 30 seconds
of a file chapter, names hidden with spoilers), and what setup() takes from an episode's binge-mode settings.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402

from .base import KodiTestCase  # noqa: E402
from .modern2027_osd_fixture import OsdTestMixin, Playlist, marker  # noqa: E402

DOT = ' \N{BULLET} '


def chapter(start, tag=None):
    return SimpleNamespace(startTime=lambda: start, tag=tag, thumb=None)


def video(**attrs):
    values = dict(
        type='movie',
        title='The Long Field',
        year='2021',
        grandparentTitle='',
        parentIndex='',
        index='',
        duration=SimpleNamespace(asInt=lambda: 2_700_000),
        ratingKey='7',
    )
    values.update(attrs)
    return values


class DisplayTestCase(OsdTestMixin, KodiTestCase):
    def setUp(self):
        super().setUp()
        self.setUpOsd()
        self.dialog = self.ready(self.osd())
        self.play(**video())

    def play(self, **attrs):
        for name, value in attrs.items():
            setattr(self.player.video, name, value)


class TitleTest(DisplayTestCase):
    def lines(self):
        self.dialog.setTitleLines()
        return self.dialog.getProperty('osd.title'), self.dialog.getProperty('osd.subtitle')

    def test_a_film(self):
        self.assertEqual(self.lines(), ('The Long Field', '2021' + DOT + '45m'))

    def test_an_episode(self):
        self.play(**video(type='episode', title='Low Tide', grandparentTitle='Harbour', parentIndex='2', index='5'))

        self.assertEqual(self.lines(), ('Low Tide', 'S2' + DOT + 'E5' + DOT + 'Harbour' + DOT + '45m'))

    def test_an_episode_title_hidden_for_spoilers(self):
        self.play(**video(type='episode', title='Low Tide', grandparentTitle='Harbour', parentIndex='2', index='5'))
        self.dialog.hideTitles = True

        self.assertEqual(self.lines(), ('Harbour', 'S2' + DOT + 'E5' + DOT + '45m'))


class ChaptersTest(DisplayTestCase):
    def setUp(self):
        super().setUp()
        self.dialog.showChapters = True
        self.dialog.markers = []

    def row(self):
        self.dialog.updateChapters()
        return [
            (item.dataSource, item.getLabel(), item.getProperty('sub'), item.getProperty('marker_preview'))
            for item in self.dialog.bigSeekControl.items
        ]

    def labels(self):
        return [label for _, label, _, _ in self.row()]

    def markers(self, *markers):
        self.player.video.markers = list(markers)
        self.dialog.markers = None

    def test_a_files_chapters(self):
        self.dialog.chapters = [chapter(0, 'Arrival'), chapter(600_000, 'The Storm')]

        self.assertEqual(self.row(), [(0, 'Arrival', '0:00', ''), (600_000, 'The Storm', '10:00', '')])
        self.assertEqual(self.dialog.getProperty('chapters.label'), 'Chapters')

    def test_names_hidden_with_episode_titles(self):
        self.dialog.chapters = [chapter(0, 'Arrival'), chapter(600_000, 'The Storm')]
        self.dialog.hideTitles = True

        self.assertEqual(self.labels(), ['Chapter 1', 'Chapter 2'])

    def test_chapters_made_from_markers(self):
        self.dialog.chapters = []
        self.markers(marker('intro', 60_000, 90_000), marker('credits', 1_500_000, 1_600_000))

        self.assertEqual(
            self.row(),
            [(60_000, 'Intro', '1:00', '1'), (90_000, 'Main', '1:30', '1'), (1_500_000, 'Credits', '25:00', '1')],
        )

    def test_two_credits_are_numbered_and_the_last_is_final(self):
        self.dialog.chapters = []
        self.markers(marker('credits', 1_400_000, 1_450_000), marker('credits', 1_500_000, 1_600_000, final=True))

        self.assertEqual(self.labels(), ['Credits #1', 'Final Credits'])

    def test_markers_near_a_file_chapter_are_left_out(self):
        self.dialog.chapters = [chapter(0, 'Arrival'), chapter(70_000, 'Opening')]
        self.markers(marker('intro', 60_000, 90_000))

        self.assertEqual(self.labels(), ['Arrival', 'Opening'])

    def test_no_chapters_an_empty_row(self):
        self.dialog.showChapters = False
        self.dialog.bigSeekControl.items = ['left over']

        self.assertEqual(self.row(), [])


class SetupTest(DisplayTestCase):
    def setUp(self):
        super().setUp()
        self.dialog.spoilerHiding = mock.Mock(return_value=(False, False))
        self.dialog.update = mock.Mock()

    def setup(self, transcoded=False, **kwargs):
        self.dialog.setup(1_600_000, SimpleNamespace(isTranscoded=transcoded), **kwargs)

    def episode(self, index='2', **settings):
        values = dict(
            binge_mode=False,
            auto_skip_intro=False,
            auto_skip_credits=False,
            show_intro_skip_early=False,
            skip_post_play_tv=False,
        )
        values.update(settings)
        self.play(
            **video(
                type='episode',
                index=index,
                title='Low Tide',
                grandparentTitle='Harbour',
                parentIndex='2',
                playbackSettings=SimpleNamespace(**values),
            )
        )

    def flags(self):
        d = self.dialog
        return d.autoSkipIntro, d.autoSkipCredits, d.showIntroSkipEarly, d.skipPostPlay

    def test_binge_mode_skips_and_moves_on(self):
        self.episode(binge_mode=True)

        self.setup()

        self.assertEqual(self.flags(), (True, True, True, True))
        self.assertTrue(self.handler.inBingeMode)

    def test_but_not_the_first_episodes_intro(self):
        self.episode(index='1', binge_mode=True)

        self.setup()

        self.assertEqual(self.flags()[0], False)

    def test_each_setting_on_its_own(self):
        self.episode(auto_skip_intro=True, skip_post_play_tv=True)

        self.setup()

        self.assertEqual(self.flags(), (True, False, False, True))

    def test_a_transcode_auto_skips_only_when_allowed(self):
        self.episode(binge_mode=True)
        with mock.patch.object(
            util,
            'getUserSetting',
            side_effect=lambda key, default=None: False if key == 'auto_skip_in_transcode' else default,
        ):
            self.setup(transcoded=True)

        self.assertEqual(self.flags()[:2], (False, False))
        self.assertEqual((self.dialog.isDirectPlay, self.dialog.isTranscoded), (False, True))

    def test_what_it_shows(self):
        self.dialog.offset = 5_000
        self.handler.playlist = Playlist()
        self.handler.playlist.isShuffled = True

        self.setup(
            offset=60_000,
            title='The Long Field',
            bif_url='http://pms.invalid/library/parts/5/indexes/sd/1000?x=1',
            chapters=[chapter(0)],
        )

        get = self.dialog.getProperty
        self.assertEqual(
            (get('video.title'), get('has.playlist'), get('shuffled'), get('has.chapters')),
            ('The Long Field', '1', '1', '1'),
        )
        self.assertEqual((self.dialog.baseOffset, self.dialog.offset, self.dialog.hasBif), (60_000, 0, True))
        self.assertEqual(self.dialog.baseURL, 'http://pms.invalid/library/parts/5/indexes/sd/{0}?x=1')
