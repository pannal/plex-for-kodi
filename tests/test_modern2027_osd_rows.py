"""
The Modern (2027) theme's OSD around its timeline (lib/windows/seekdialog_modern2027.py): the play queue row (built only when the queue
has changed, an item's title and second line, spoilers hidden as set, OK plays an item), both card rows kept on what's
playing while out of sight, the OSD's properties (the play queue's state, the other parts' time on direct play), the
preview index downloads and the chapter cards switching to them, which spoilers an item hides, and the OSD's first
start-up (its rows, buttons and play queue events).
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import plexobjects  # noqa: E402
from plexnet import util as pnUtil  # noqa: E402

from lib import util  # noqa: E402
from lib.windows import kodigui, previews  # noqa: E402

from .base import KodiTestCase  # noqa: E402
from .modern2027_osd_fixture import Control, OsdTestMixin, Playlist, Row  # noqa: E402

BULLET = ' \N{BULLET} '


class Image:
    """A Plex image attribute: the transcoded URL it'd give, with any spoiler options."""

    def __init__(self, name):
        self.name = name

    def asTranscodedImageURL(self, w, h, **options):
        return '{0}@{1}x{2}{3}'.format(self.name, w, h, ''.join(sorted(options)))


def episode(key, title, season, number, minutes=44):
    return SimpleNamespace(
        ratingKey=key,
        type='episode',
        title=title,
        parentIndex=season,
        index=number,
        grandparentTitle='The Show',
        duration=plexobjects.PlexValue(str(minutes * 60_000)),
        thumb=Image('thumb-' + key),
    )


def film(key, title, year):
    return SimpleNamespace(
        ratingKey=key,
        type='movie',
        title=title,
        year=year,
        duration=plexobjects.PlexValue('0'),
        art=Image('art-' + key),
    )


class ListRow(Row):
    """A card row Kodi scrolls: the positions it was told to select."""

    def __init__(self, items=()):
        super().__init__()
        self.items = list(items)
        self.selected = []

    def selectItem(self, pos):
        self.selected.append(pos)

    def getSelectedItem(self):
        return self.items[self.selected[-1]] if self.selected else None

    def __iter__(self):
        return iter(self.items)


class RowTestCase(OsdTestMixin, KodiTestCase):
    def setUp(self):
        super().setUp()
        self.setUpOsd()
        self.clock(1000.0)

    def build(self, playlist=None):
        dialog = self.ready(self.osd(playlist=playlist))
        dialog.offset = 130_000
        dialog.getNoSpoilers = lambda item=None, show=None: 'off'
        self.player.video.ratingKey = '2'
        return dialog

    def thumb(self, name):
        return '{0}@{1}x{2}'.format(name, *self.dialog.CHAPTER_THUMB_DIM)


class QueueRowTest(RowTestCase):
    def setUp(self):
        super().setUp()
        self.playlist = Playlist()
        self.playlist.items = lambda: [
            episode('1', 'Pilot', 1, 1),
            episode('2', 'Second', 1, 2),
            SimpleNamespace(ratingKey='3', type='track', duration=plexobjects.PlexValue('180000')),
            film('4', 'A Film', 2024),
        ]
        self.dialog = self.build(self.playlist)
        self.dialog._queueRowStale = True

    def row(self):
        return [
            (mli.dataSource, mli.getLabel(), mli.getProperty('sub'), mli.getProperty('playing'))
            for mli in self.dialog.queueControl.items
        ]

    def test_the_queues_items_the_playing_one_marked(self):
        self.dialog.refreshQueueRow()

        runtime = util.durationToShortText(44 * 60_000, noSpaces=True)
        self.assertEqual(
            self.row(),
            [
                (0, 'Pilot', BULLET.join(('S1', 'E1', 'The Show', runtime)), ''),
                (1, 'Second', BULLET.join(('S1', 'E2', 'The Show', runtime)), '1'),
                (3, 'A Film', '2024', ''),
            ],
        )
        self.assertEqual((self.dialog._queuePlayingPos, self.dialog.getProperty('has.queue')), (1, '1'))
        self.assertEqual(
            [mli.thumbnailImage for mli in self.dialog.queueControl.items],
            [self.thumb('thumb-1'), self.thumb('thumb-2'), self.thumb('art-4')],
        )

    def test_only_rebuilt_once_the_queue_changes(self):
        self.dialog.refreshQueueRow()
        self.dialog.queueControl.items = []

        self.dialog.refreshQueueRow()
        unchanged = self.row()
        self.dialog._queueRowStale = True
        self.dialog.refreshQueueRow()

        self.assertEqual((unchanged, len(self.row())), ([], 3))

    def test_a_single_item_is_no_queue(self):
        self.playlist.items = lambda: [episode('2', 'Second', 1, 2)]

        self.dialog.refreshQueueRow()

        self.assertEqual((self.row(), self.dialog.getProperty('has.queue')), ([], ''))

    def test_unwatched_episodes_hide_their_spoilers(self):
        dialog = self.dialog
        dialog.getNoSpoilers = lambda item=None, show=None: 'unwatched' if item.type == 'episode' else 'off'
        dialog.hideSpoilers = lambda item, **kwargs: item.ratingKey == '1'
        dialog.noTitles = True
        dialog.getThumbnailOpts = lambda item, hide_spoilers=None, **kwargs: {'blur': 16} if hide_spoilers else {}

        dialog.refreshQueueRow()

        first, second = dialog.queueControl.items[:2]
        self.assertEqual((first.getLabel(), second.getLabel()), (util.T(33008, ''), 'Second'))
        self.assertEqual(
            (first.thumbnailImage, second.thumbnailImage), (self.thumb('thumb-1') + 'blur', self.thumb('thumb-2'))
        )

    def test_ok_plays_an_item_from_the_start(self):
        self.dialog.refreshQueueRow()
        self.dialog.queueControl = ListRow(self.dialog.queueControl.items)
        self.dialog.queueControl.selectItem(2)
        self.dialog.showOSD()

        self.dialog.queueItemSelected()

        self.assertEqual(self.player.told[-1], ('action', {'action': 'playAt', 'pos': 3}))
        self.assertEqual(self.dialog.getProperty('show.OSD'), '')


class SyncRowsTest(RowTestCase):
    def setUp(self):
        super().setUp()
        dialog = self.dialog = self.build()
        chapters = [kodigui.ManagedListItem(str(at), data_source=at) for at in (0, 60_000, 120_000, 180_000)]
        dialog.bigSeekControl, dialog.queueControl = ListRow(chapters), ListRow(['a', 'b', 'c'])
        dialog._queuePlayingPos = 2
        dialog.lastFocusID = dialog.MAIN_BUTTON_ID

    def test_the_rows_follow_whats_playing(self):
        self.dialog.syncRows()

        self.assertEqual((self.dialog.bigSeekControl.selected, self.dialog.queueControl.selected), ([2], [2]))

    def test_kodi_is_only_told_of_a_change(self):
        self.dialog.syncRows()
        self.dialog.offset = 190_000
        self.dialog.syncRows()

        self.assertEqual((self.dialog.bigSeekControl.selected, self.dialog.queueControl.selected), ([2, 3], [2]))

    def test_not_the_row_with_focus_or_one_still_fading_out(self):
        dialog = self.dialog
        dialog.lastFocusID = dialog.BIG_SEEK_LIST_ID
        dialog._rowLeftAt = {dialog.QUEUE_LIST_ID: 1000.0}

        dialog.syncRows()

        self.assertEqual((dialog.bigSeekControl.selected, dialog.queueControl.selected), ([], []))

    def test_not_before_the_rows_exist(self):
        self.dialog.initialized = False

        self.dialog.syncRows()

        self.assertEqual(self.dialog.bigSeekControl.selected, [])


class PropertiesTest(RowTestCase):
    def setUp(self):
        super().setUp()
        self.playlist = Playlist()
        self.playlist.isRemote = False
        dialog = self.dialog = self.build(self.playlist)
        dialog.started = True
        video = self.player.video
        video.type, video.title, video.year, video.duration = 'movie', 'A Film', 2024, plexobjects.PlexValue('0')
        self.player.playerObject.hasMoreParts = lambda: False
        ENV.infolabels['Player.ProgressCache'] = '0'

    def test_the_play_queues_state(self):
        self.playlist.isRepeat, self.playlist.isShuffled = True, True

        self.dialog.updateProperties()

        self.assertEqual(
            [self.dialog.getProperty(p) for p in ('has.playlist', 'pq.repeat', 'pq.repeat.one', 'pq.shuffled')],
            ['1', '1', '', '1'],
        )
        self.assertTrue(self.dialog._queueRowStale)

    def test_none_without_a_play_queue(self):
        self.dialog.updateProperties()
        self.dialog.handler.playlist = None

        self.dialog.updateProperties()

        self.assertEqual(
            [self.dialog.getProperty(p) for p in ('has.playlist', 'pq.repeat', 'pq.shuffled')], ['', '', '']
        )

    def test_direct_play_adds_the_other_parts_time(self):
        third = SimpleNamespace(partDuration=1_200_000, nextPart=None)
        second = SimpleNamespace(partDuration=2_400_000, nextPart=third)
        self.player.playerObject.metadata = SimpleNamespace(nextPart=second)
        self.player.playerObject.hasMoreParts = lambda: True

        self.dialog.updateProperties()

        expected = ' (+{})'.format(util.durationToShortText(3_600_000, shortHourMins=True))
        self.assertEqual((self.dialog.getProperty('time.add'), self.dialog.getProperty('direct.play')), (expected, '1'))

    def test_after_a_seek_focus_goes_back_to_the_timeline(self):
        self.dialog.fromSeek = 1000.0
        self.dialog.setFocusId = mock.Mock()

        self.dialog.updateProperties()

        self.dialog.setFocusId.assert_called_once_with(self.dialog.MAIN_BUTTON_ID)
        self.assertEqual(self.dialog.fromSeek, 0)

    def test_nothing_before_it_has_started(self):
        self.dialog.started = False

        self.dialog.updateProperties()

        self.assertEqual(self.dialog.getProperty('has.playlist'), '')


class Part:
    def __init__(self, part_id, hd=None, sd=None):
        self.id, self.paths = part_id, {'hd': hd, 'sd': sd}
        self.duration = plexobjects.PlexValue('800000')

    def getIndexPath(self, quality):
        return self.paths[quality]


class PreviewsTest(RowTestCase):
    def setUp(self):
        super().setUp()
        dialog = self.dialog = self.build()
        dialog.hasBif, dialog.hidePreviews = True, False
        playerObject = self.player.playerObject
        playerObject.media.parts = [
            Part(5, hd='/library/parts/5/indexes/hd'),
            Part(6, sd='/library/parts/6/indexes/sd'),
            Part(7),
        ]
        self.server = object()
        playerObject.item = SimpleNamespace(getServer=lambda: self.server)
        ENV.cond_visibility['Player.HasVideo'] = True
        self.start = mock.Mock()
        self.patch(previews.store, 'start', self.start)

    def test_once_playing_each_parts_index_is_downloaded(self):
        self.dialog.startPreviews()
        self.dialog.startPreviews()

        self.start.assert_called_once_with(
            [(5, '/library/parts/5/indexes/hd'), (6, '/library/parts/6/indexes/sd')],
            self.server,
            on_ready=self.dialog.onPreviewsReady,
        )

    def test_not_when_there_are_none_to_show(self):
        cases = [
            ('no previews', 'dialog', 'hasBif', False),
            ('hidden for spoilers', 'dialog', 'hidePreviews', True),
            ('before the resume seek', 'handler', 'waitingForSOS', True),
            ('in another player', 'player', 'isExternal', True),
        ]
        for label, owner, name, value in cases:
            with self.subTest(label), mock.patch.object(getattr(self, owner), name, value):
                self.dialog.startPreviews()
        ENV.cond_visibility['Player.HasVideo'] = False
        self.dialog.startPreviews()

        self.start.assert_not_called()

    def test_the_chapter_cards_switch_to_the_downloaded_pictures(self):
        cards = [
            kodigui.ManagedListItem(
                'Intro', thumbnailImage='http://pms.invalid/bif/0', data_source=0, properties={'marker_preview': '1'}
            ),
            kodigui.ManagedListItem('Chapter 2', thumbnailImage='chapter.jpg', data_source=300_000),
        ]
        self.dialog.bigSeekControl = ListRow(cards)

        with mock.patch.object(self.dialog, 'localPreview', return_value='special://temp/previews/5/0.jpg'):
            self.dialog.onPreviewsReady()

        self.assertEqual([c.thumbnailImage for c in cards], ['special://temp/previews/5/0.jpg', 'chapter.jpg'])

    def test_a_scans_server_pictures_one_per_step(self):
        with mock.patch.object(self.dialog, 'localPreview', return_value=None):
            pictures = [self.dialog.previewImage(offset, scanning=True) for offset in (61_000, 62_500)]

        self.assertEqual(
            pictures,
            [
                ('http://pms.invalid/library/parts/5/indexes/sd/60000', False),
                ('http://pms.invalid/library/parts/5/indexes/sd/62000', False),
            ],
        )


class SpoilerHidingTest(RowTestCase):
    def setUp(self):
        super().setUp()
        self.dialog = self.build()

    def hiding(self, options, hide, video_type='episode'):
        self.dialog.no_spoilers = options
        with mock.patch.object(self.dialog, 'hideSpoilers', **hide):
            return self.dialog.spoilerHiding(SimpleNamespace(type=video_type))

    def test_what_an_unwatched_episode_hides(self):
        cases = [
            ([], (False, False)),
            (['blur_chapters'], (True, False)),
            (['no_unwatched_episode_titles'], (False, True)),
            (['blur_chapters', 'no_unwatched_episode_titles'], (True, True)),
        ]
        for options, expected in cases:
            with self.subTest(options=options):
                self.assertEqual(self.hiding(options, {'return_value': True}), expected)

    def test_a_watched_one_hides_nothing(self):
        both = ['blur_chapters', 'no_unwatched_episode_titles']

        self.assertEqual(self.hiding(both, {'return_value': False}), (False, False))

    def test_when_it_cant_tell_an_episode_hides(self):
        failing = {'side_effect': RuntimeError('no genres')}
        both = ['blur_chapters', 'no_unwatched_episode_titles']

        self.assertEqual(
            (self.hiding(both, failing), self.hiding(both, failing, 'movie')), ((True, True), (False, False))
        )


class FirstInitTest(RowTestCase):
    def setUp(self):
        super().setUp()
        self.playlist = Playlist()
        self.dialog = self.osd(playlist=self.playlist)
        self.dialog.getControl = lambda control_id: Control(y=control_id)
        # the buttons shown are a per-user setting
        self.patch(pnUtil, 'ACCOUNT', SimpleNamespace(ID='1'))
        for name in ('updateProperties', 'updateChapters', 'videoSettingsHaveChanged', 'update'):
            self.patch(self.dialog, name, mock.Mock())

    def test_its_rows_buttons_and_labels(self):
        util.setSetting('player_show_buttons.1', '["skip_intro"]')

        self.dialog._onFirstInit()

        dialog = self.dialog
        self.assertEqual((dialog.initialized, dialog.getProperty('initialized')), (True, '1'))
        self.assertEqual((dialog._markerY, dialog._bifY), (dialog.SELECTION_INDICATOR, dialog.BIF_IMAGE_ID))
        self.assertEqual(
            (dialog.bigSeekControl.controlID, dialog.queueControl.controlID),
            (dialog.BIG_SEEK_LIST_ID, dialog.QUEUE_LIST_ID),
        )
        self.assertEqual(
            (dialog.showSkipIntro, dialog.showSkipCredits, dialog.getProperty('nav.quick_subtitles')), (True, False, '')
        )
        self.assertEqual(dialog.getProperty('queue.label'), util.T(35079, 'Play queue'))
        for step in ('updateProperties', 'updateChapters', 'videoSettingsHaveChanged', 'update'):
            getattr(dialog, step).assert_called_once_with()

    def test_older_custom_layout_without_glow_still_opens_and_resizes(self):
        dialog = self.dialog
        controls: dict[int, Control] = {}

        def get_control(control_id):
            if control_id == 214:
                raise RuntimeError("Non-Existent Control 214")
            return controls.setdefault(control_id, Control(y=control_id))

        dialog.getControl = get_control
        dialog.onFirstInit()
        self.assertEqual(dialog.getProperty('initialized'), '1')
        self.assertEqual(dialog.queueControl.controlID, dialog.QUEUE_LIST_ID)
        dialog.setProperty('nav.next', '')
        dialog.updateInlineLayout()
        width = controls[dialog.SEEKBAR_TRACK_ID].width
        dialog.setProperty('nav.next', '1')
        dialog.updateInlineLayout()
        self.assertLess(controls[dialog.SEEKBAR_TRACK_ID].width, width)
        self.assertEqual(controls[dialog.MAIN_BUTTON_ID].width, controls[dialog.SEEKBAR_TRACK_ID].width)

    def test_the_play_queues_changes_update_it(self):
        self.dialog._onFirstInit()
        self.dialog.updateProperties.reset_mock()

        self.playlist.trigger('change')
        self.playlist.trigger('current.changed')

        self.assertEqual(self.dialog.updateProperties.call_count, 2)

    def test_coreelecs_vs10_button(self):
        for vs10, shown in ((True, '1'), (False, '')):
            with self.subTest(vs10=vs10), mock.patch.object(util, 'CE_VS10', vs10):
                util.setSetting('player_show_buttons', '')

                self.dialog._onFirstInit()

                self.assertEqual(self.dialog.getProperty('nav.vs10'), shown)
