"""
The skip button for intros, credits, recaps and previews in the Modern (2027) theme's OSD (lib/windows/seekdialog_modern2027.py,
displayMarkers()): shown from 3 seconds before a marker, into the OSD after its timeout; with auto-skip on, a
countdown (held while paused, seeking or with the OSD open) and then the skip; never auto-skipping the last episode's
credits; a final credits marker going to the next episode or stopping; an intro at the very start skipped on start.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402

from .base import KodiTestCase  # noqa: E402
from .test_osd import BUTTON_LABEL, PICTURE_LABEL, button, picture  # noqa: E402
from .modern2027_osd_fixture import PAUSED, OsdTestMixin, Playlist, marker  # noqa: E402

import json  # noqa: E402

INTRO = (60_000, 90_000)
CREDITS = (1_500_000, 1_600_000)


class MarkerTestCase(OsdTestMixin, KodiTestCase):
    def setUp(self):
        super().setUp()
        self.setUpOsd()
        self.patch(util.addonSettings, 'autoSkipOffset', 3)
        ENV.infolabels[PICTURE_LABEL] = json.dumps(picture())
        ENV.infolabels[BUTTON_LABEL] = json.dumps(button())
        self.dialog = self.osd(duration=1_600_000)
        self.dialog.setFocusId = mock.Mock()
        self.markers(marker('intro', *INTRO, ident=1), marker('credits', *CREDITS, final=True, ident=2))
        self.showing(False)

    def markers(self, *markers):
        self.player.video.markers = list(markers)
        self.dialog.markers = None  # read again from the video

    def at(self, ms, **kwargs):
        self.dialog.offset = ms
        return self.dialog.displayMarkers(**kwargs)

    def shown(self):
        """The button on its own, the button in the OSD only, its name."""
        get = self.dialog.getProperty
        return get('show.markerSkip'), get('show.markerSkip_OSDOnly'), get('skipMarkerName')


class ButtonTest(MarkerTestCase):
    def test_no_marker_no_button(self):
        self.assertFalse(self.at(30_000))

        self.assertEqual(self.shown()[:2], ('', ''))

    def test_shown_and_focused_from_3_seconds_before(self):
        self.at(56_999)
        before = self.shown()[0]

        self.at(57_000)

        self.assertEqual((before, self.shown()), ('', ('1', '', 'Skip intro')))
        self.dialog.setFocusId.assert_called_with(self.dialog.SKIP_MARKER_BUTTON_ID)

    def test_part_two_uses_its_own_credits_marker(self):
        from types import SimpleNamespace

        self.player.video.type = 'movie'
        self.player.video.title = 'Example'
        self.dialog.setTitleLines = mock.Mock()
        self.at(100000)
        self.dialog.onPlayBackEnded()
        self.player.video.markers = [marker('credits', 3100000, 3200000, final=True, ident=5)]
        self.player.playerObject.startOffset = 1600
        self.dialog.setup(3200000, SimpleNamespace(isTranscoded=False), offset=1600000, keepMarkerDef=True)
        self.at(1500000)
        after_transition = self.shown()[0]
        self.dialog.resetMarkerStates()
        self.at(1500000)
        self.assertEqual(self.shown()[0], '1')
        self.assertEqual(after_transition, '1')

    def test_into_the_osd_after_its_timeout(self):
        clock = self.clock()
        self.dialog.skipIntroButtonTimeout = 10
        self.at(60_000)
        clock.now += 9
        self.at(61_000)
        still = self.shown()

        clock.now += 1
        self.at(62_000)

        self.assertEqual((still, self.shown()), (('1', '', 'Skip intro'), ('1', '1', 'Skip intro')))

    def test_leaving_the_marker_starts_it_afresh(self):
        self.at(60_000)
        intro = self.dialog._currentMarker
        intro['hidden'] = intro['skipped'] = True

        self.at(95_000)

        self.assertEqual((intro['hidden'], intro['skipped'], self.dialog._currentMarker), (False, False, None))
        self.assertEqual(self.shown()[:2], ('', ''))

    def test_turned_off_markers_arent_shown(self):
        self.dialog.showSkipIntro = False

        self.assertFalse(self.at(60_000))

        self.assertEqual(self.shown()[0], '')

    def test_an_early_intro_shown_from_the_start(self):
        self.patch(util.addonSettings, 'skipIntroButtonShowEarlyThreshold2', 120)
        self.dialog.showIntroSkipEarly = True

        self.at(1_000)

        self.assertEqual(self.shown(), ('1', '', 'Skip intro'))

    def test_markers_that_cant_be_right(self):
        self.patch(util.addonSettings, 'introMarkerMaxOffset', 600)
        self.markers(
            marker('intro', 700_000, 720_000),  # later than intros come
            marker('credits', 1_700_000, 1_800_000),  # after the end
            marker('credits', 1_550_000, 1_700_000),  # ends after the end
            marker('commercial', 10_000, 20_000),  # not a kind with a button
        )

        self.at(1_560_000)

        self.assertEqual(
            [(m['marker_type'], m['marker'].startTimeOffset, m['marker'].endTimeOffset) for m in self.dialog.markers],
            [('credits', 1_550_000, 1_600_000)],
        )

    def test_an_intro_in_a_later_part_is_measured_from_the_start_of_that_part(self):
        # Silo shifts a later file's markers onto the title's timeline: 60 s into part two is at 1660 s
        self.patch(util.addonSettings, 'introMarkerMaxOffset', 600)
        self.dialog = self.osd(duration=3_200_000)
        self.player.playerObject.startOffset = 1600
        self.dialog.setFocusId = mock.Mock()
        self.markers(marker('intro', 1_660_000, 1_690_000))
        self.showing(False)

        self.at(1_600_000)

        self.assertEqual([m['marker'].startTimeOffset for m in self.dialog.markers], [1_660_000])

    def test_without_plex_pass_no_markers(self):
        self.dialog._enableMarkerSkip = False

        self.assertFalse(self.at(60_000))
        self.assertEqual(self.dialog.markers, [])

    def test_first_credit_threshold_follows_time_not_button_visibility(self):
        from lib import player

        self.handler.creditMarkerHit = None
        self.player.video.has_credit_markers = True
        self.player.video.server.prefs = {
            'LibraryVideoPlayedAtBehaviour': 2,
            'LibraryVideoPlayedThreshold': 90,
        }
        h = player.SeekPlayerHandler(self.player)
        h.duration = 1600000
        results = []
        for ms in (1498000, 1500000, 1501000):
            self.at(ms)
            h.creditMarkerHit = self.handler.creditMarkerHit
            results.append(h.getVideoWatched(ref=ms))
        self.assertEqual(results, [False, True, True])

    def test_credits_tell_the_player_a_credits_marker_was_reached(self):
        self.handler.creditMarkerHit = None

        self.markers(
            marker('credits', 1_400_000, 1_450_000, ident=1),
            marker('credits', *CREDITS, final=True, ident=2),
        )
        self.at(1_400_000)
        first = self.handler.creditMarkerHit
        self.at(1_500_000)

        self.assertEqual((first, self.handler.creditMarkerHit), ('first', 'final'))

    def test_previewing_a_seek_does_not_count_as_reaching_the_final_marker(self):
        self.handler.creditMarkerHit = None
        self.dialog._seeking = True
        self.at(30_000, offset=CREDITS[0])
        self.assertIsNone(self.handler.creditMarkerHit)
        self.dialog._seeking = False
        self.at(CREDITS[0])
        self.assertEqual(self.handler.creditMarkerHit, 'final')

    def test_the_last_episodes_credits_arent_auto_skipped(self):
        self.dialog.autoSkipCredits = self.dialog.bingeMode = True
        self.handler.playlist = Playlist(has_next=False)

        self.at(1_500_000)

        self.assertEqual(self.shown(), ('1', '', 'Skip credits'))
        self.handler.seek.assert_not_called()


class AutoSkipTest(MarkerTestCase):
    def setUp(self):
        super().setUp()
        self.dialog.autoSkipIntro = True

    def names(self, ticks, at=60_000):
        names = []
        for _ in range(ticks):
            self.at(at)
            names.append(self.dialog.getProperty('skipMarkerName'))
        return names

    def test_a_countdown_then_the_skip(self):
        names = self.names(4)
        counting = self.dialog.getProperty('marker.countdown')
        self.handler.seek.assert_not_called()

        self.assertTrue(self.at(60_000))

        self.assertEqual(
            names, ['Skipping intro (3)', 'Skipping intro (2)', 'Skipping intro (1)', '  Skipping intro   ']
        )
        self.assertEqual(counting, '1')
        self.handler.seek.assert_called_once_with(91_000, settings_changed=False, skip_alt_seek_fix=False)
        self.assertEqual(self.shown()[:2], ('', ''))

    def test_the_countdown_holds(self):
        self.at(60_000)
        self.player.playState = PAUSED
        self.at(60_000)
        self.player.playState = 'playing'
        self.showing(True)
        self.at(60_000)
        self.showing(False)
        self.dialog._seeking = True

        self.at(60_000)

        self.assertEqual(self.dialog.getProperty('skipMarkerName'), 'Skipping intro (3)')
        self.handler.seek.assert_not_called()

    def test_cancelling_the_countdown(self):
        self.at(60_000)

        self.assertFalse(self.dialog.displayMarkers(cancelTimer=True))
        self.at(61_000)

        intro = self.dialog._currentMarker
        self.assertEqual((intro['markerAutoSkipped'], intro['hidden']), (True, True))
        self.assertEqual(self.shown(), ('', '1', 'Skip intro'))
        self.handler.seek.assert_not_called()

    def test_concurrent_cancel_and_tick_are_serialized(self):
        import threading
        self.names(4)  # countdown -> 0
        entered = threading.Event()
        release = threading.Event()
        cancel_done = threading.Event()
        orig_get = self.dialog.getCurrentMarkerDef

        def slow_get(offset=None):
            entered.set()
            release.wait(timeout=2)
            return orig_get(offset=offset)

        self.dialog.getCurrentMarkerDef = slow_get

        def run_tick():
            self.at(60_000)

        def run_cancel():
            self.dialog.displayMarkers(cancelTimer=True)
            cancel_done.set()

        tick_thread = threading.Thread(target=run_tick)
        cancel_thread = threading.Thread(target=run_cancel)
        tick_thread.start()
        try:
            self.assertTrue(entered.wait(timeout=2))
            self.dialog.getCurrentMarkerDef = orig_get

            cancel_thread.start()
            self.assertFalse(cancel_done.wait(timeout=0.05), 'cancel ran concurrently inside displayMarkers')
        finally:
            release.set()
            tick_thread.join(timeout=2)
            if cancel_thread.is_alive():
                cancel_thread.join(timeout=2)
        self.assertTrue(cancel_done.is_set())
        self.handler.seek.assert_called_once()

    def test_an_intro_at_the_start_is_skipped_on_start(self):
        self.markers(marker('intro', 1_000, 30_000))

        first = self.dialog.displayMarkers(onlyReturnIntroMD=True, offset=0)
        marked = self.dialog.displayMarkers(onlyReturnIntroMD=True, setSkipped=True, offset=0)
        again = self.dialog.displayMarkers(onlyReturnIntroMD=True, offset=0)

        self.assertEqual((first, marked, again), (31_000, 31_000, False))

    def test_a_later_intro_isnt_skipped_on_start(self):
        self.assertFalse(self.dialog.displayMarkers(onlyReturnIntroMD=True, offset=58_000))

    def test_markers_before_a_resume_point_count_as_skipped(self):
        self.dialog.displayMarkers(setMarkersSkipped=True, offset=1_000_000)

        self.assertEqual([m['markerAutoSkipped'] for m in self.dialog.markers], [True, False])
        self.assertEqual(self.names(1), ['Skip intro'])


class FinalMarkerTest(MarkerTestCase):
    def setUp(self):
        super().setUp()
        self.dialog.autoSkipCredits = True

    def test_binge_mode_goes_to_the_next_episode(self):
        self.dialog.bingeMode = True
        self.handler.playlist = Playlist()

        self.assertTrue(self.at(1_500_000, immediate=True))

        self.assertEqual((self.player.told, self.handler.queuingNext, self.dialog._ignoreTick), (['stop'], True, True))
        self.handler.updateNowPlaying.assert_called_once_with(state='stopped', t=1_599_000, overrideChecks=True)

    def test_without_binge_mode_playback_stops(self):
        self.handler.playlist = Playlist()

        self.assertTrue(self.at(1_500_000, immediate=True))

        self.assertEqual((self.player.told, self.handler.endedManually), (['stop'], True))

    def test_the_last_video_stops(self):
        self.assertFalse(self.at(1_500_000, immediate=True))

        self.assertEqual((self.player.told, self.handler.stoppedManually), (['stop'], True))

    def test_final_credits_before_the_end_are_only_skipped(self):
        self.markers(marker('credits', 1_400_000, 1_500_000, final=True))

        self.assertFalse(self.at(1_400_000, immediate=True))

        self.handler.seek.assert_called_once_with(1_500_000, settings_changed=False, skip_alt_seek_fix=False)
        self.assertEqual(self.player.told, [])
