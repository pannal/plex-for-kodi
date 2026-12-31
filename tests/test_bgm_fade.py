# coding=utf-8
"""
lib/player.py - theme music fade ownership.

Rapid navigation queues one theme per screen, BGThreader runs three tasks at once, and every window close
spawns its own fade-out thread. They all drive the one global Kodi volume, so a fade that has been superseded
has to drop out instead of finishing its ramp - and must never stop the player, because by then the player is
playing the theme that replaced it.

Supersession is injected on an exact volume write rather than raced in with sleeps, so these stay deterministic.

Importing lib.player starts its monitor thread, which spins until Kodi says abort; setting abort_requested
first lets it exit immediately.
"""

from __future__ import absolute_import

import threading

from kodienv import ENV

ENV.abort_requested = True
from lib import player  # noqa: E402
from lib.windows.mixins import thememusic  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class FakePlayer(object):
    """Only the surface BGMPlayerHandler actually touches."""

    def __init__(self):
        self.bgmGeneration = 0
        self.bgmPlaying = True
        self.stopCalls = 0

    def stop(self):
        self.stopCalls += 1

    def isPlayingAudio(self):
        return True


class RecordingHandler(player.BGMPlayerHandler):
    """
    Records volume writes instead of issuing them, and runs an optional hook on the Nth write so a theme
    switch can be dropped in at a chosen point of the ramp.
    """

    def __init__(self, *args, **kwargs):
        self.volumes = []
        self.onWrite = None
        self.startVolume = 20
        player.BGMPlayerHandler.__init__(self, *args, **kwargs)

    def getVolume(self):
        # _getVolume() delegates here, so this covers both read paths
        return self.startVolume

    def _setVolume(self, vlm, wait=True):
        self.volumes.append(int(vlm))
        if self.onWrite:
            self.onWrite(len(self.volumes))


class BGMFadeOwnershipTest(KodiTestCase):
    def setUp(self):
        KodiTestCase.setUp(self)
        ENV.abort_requested = False
        self.player = FakePlayer()

    def handler(self, rating_key="1", old_volume=None):
        return RecordingHandler(self.player, [None, 20, rating_key], old_volume=old_volume)

    def switchTheme(self):
        """What playBackgroundMusic does when it installs a new handler."""
        self.player.bgmGeneration += 1

    # the theme that still owns the player

    def test_current_fade_runs_its_ramp_and_stops_the_player(self):
        h = self.handler()
        h.fade(0, fast=True, stop=True)

        self.assertTrue(h.volumes)
        self.assertEqual(h.volumes[0], 20)
        self.assertEqual(h.volumes[-1], 1, "fade out must land on 1, never 0")
        self.assertEqual(self.player.stopCalls, 1)

    # superseded by a newer theme

    def test_fade_superseded_before_it_starts_writes_nothing(self):
        h = self.handler()
        self.switchTheme()
        h.fade(0, fast=True, stop=True)

        self.assertEqual(h.volumes, [])
        self.assertEqual(self.player.stopCalls, 0)

    def test_fade_superseded_mid_ramp_drops_out_and_leaves_the_player_alone(self):
        h = self.handler()

        def switchOnSecondWrite(n):
            if n == 2:
                self.switchTheme()

        h.onWrite = switchOnSecondWrite
        h.fade(0, stop=True)

        # stopped at the ownership check of the step after the switch, and never wrote the final target
        self.assertEqual(len(h.volumes), 2)
        self.assertEqual(self.player.stopCalls, 0,
                         "a superseded fade stopping the player kills the theme that replaced it")

    def test_newer_fade_on_the_same_handler_retires_the_older_one(self):
        h = self.handler()

        def startAnotherFade(n):
            if n == 1:
                h.fadeSeq += 1  # what a second fade() entry does

        h.onWrite = startAnotherFade
        h.fade(0, stop=True)

        self.assertEqual(len(h.volumes), 1)
        self.assertEqual(self.player.stopCalls, 0)

    # the user's volume across a switch

    def test_old_volume_carries_across_a_theme_switch(self):
        h = self.handler(old_volume=42)
        self.assertEqual(h.oldVolume, 42,
                         "re-reading here records a mid-fade volume as the user's own")

    def test_old_volume_is_read_when_no_theme_preceded_us(self):
        self.assertEqual(self.handler().oldVolume, 20)

    # stop events

    def test_stop_for_the_current_theme_restores_the_volume(self):
        h = self.handler(old_volume=55)
        h.onPlayBackStopped(rm=False)

        self.assertFalse(self.player.bgmPlaying)
        self.assertEqual(h.volumes, [55])

    def test_fade_out_with_audio_already_gone_restores_volume_when_current(self):
        h = self.handler(old_volume=55)
        self.player.isPlayingAudio = lambda: False
        h.fadeOut()

        self.assertEqual(h.volumes, [55])

    def test_fade_out_with_audio_already_gone_leaves_a_superseded_theme_alone(self):
        # the deferred thread can land here after a new theme replaced us but before its audio is up
        h = self.handler(old_volume=55)
        self.player.isPlayingAudio = lambda: False
        self.switchTheme()
        h.fadeOut()

        self.assertEqual(h.volumes, [],
                         "the last unguarded volume write in the BGM path")

    def test_stop_for_a_superseded_theme_leaves_volume_and_state_alone(self):
        h = self.handler(old_volume=55)
        self.switchTheme()
        h.onPlayBackStopped(rm=False)

        self.assertTrue(self.player.bgmPlaying,
                        "the theme that replaced ours is still playing")
        self.assertEqual(h.volumes, [],
                         "restoring the pre-BGM volume here would drop the live theme mid-playback")

    # stop events arriving during a fade. Kodi delivers player callbacks on whichever thread is inside
    # waitForAbort(), so a fade on the UI thread can have the stop event run on top of it.

    def limitWaits(self, limit=50):
        """Turn a wait that would never end into a failure instead of a hung test run."""
        calls = []
        real = player.util.MONITOR.waitFor

        def waitFor(*args, **kwargs):
            calls.append(1)
            if len(calls) > limit:
                raise AssertionError("still waiting after {} rounds".format(limit))

        player.util.MONITOR.waitFor = waitFor
        self.addCleanup(setattr, player.util.MONITOR, 'waitFor', real)

    def test_stop_event_inside_our_own_fade_does_not_wait_for_it(self):
        self.limitWaits()
        h = self.handler(old_volume=55)

        def stopOnSecondWrite(n):
            if n == 2:
                h.onPlayBackStopped(rm=False)

        h.onWrite = stopOnSecondWrite
        h.fade(0)

        self.assertFalse(self.player.bgmPlaying)
        self.assertEqual(h.volumes[-1], 55, "the fade must not leave the volume at its own target")

    def test_stop_event_on_the_last_fade_step_keeps_the_restored_volume(self):
        self.limitWaits()
        h = self.handler(old_volume=55)

        def stopOnLastStep(n):
            if n == 6:  # a fast fade writes six steps, then its final target
                h.onPlayBackStopped(rm=False)

        h.onWrite = stopOnLastStep
        h.fade(0, fast=True)

        self.assertFalse(self.player.bgmPlaying)
        self.assertEqual(h.volumes[-1], 55)

    def test_stop_event_still_waits_for_a_fade_on_another_thread(self):
        h = self.handler(old_volume=55)
        inFade, release = threading.Event(), threading.Event()
        real = player.util.MONITOR.waitFor

        def holdOnSecondWrite(n):
            if n == 2:
                inFade.set()
                release.wait(5)

        def waitFor(*args, **kwargs):
            if threading.current_thread() is not fade:
                release.set()  # only reached if the stop event really waits
            return real(*args, **kwargs)

        h.onWrite = holdOnSecondWrite
        fade = threading.Thread(target=h.fade, args=(0,))
        player.util.MONITOR.waitFor = waitFor
        self.addCleanup(setattr, player.util.MONITOR, 'waitFor', real)

        fade.start()
        self.assertTrue(inFade.wait(5))
        h.onPlayBackStopped(rm=False)
        waited = release.is_set()
        release.set()
        fade.join(5)

        self.assertTrue(waited, "the restored volume could be overwritten by the fade")
        self.assertFalse(fade.is_alive())
        self.assertEqual(h.volumes[-1], 55)

    def test_deferred_fade_does_not_stop_the_player_once_the_theme_has_stopped(self):
        # by the time the fade notices, playVideo() may already be starting the next item
        self.limitWaits()
        h = self.handler(old_volume=55)

        def stopOnSecondWrite(n):
            if n == 2:
                h.onPlayBackStopped(rm=False)

        h.onWrite = stopOnSecondWrite
        h.fade(0, stop=True)

        self.assertEqual(self.player.stopCalls, 0)


class ThemelessScreenTest(KodiTestCase):
    def test_opening_a_screen_without_a_theme_does_not_fade_on_the_ui_thread(self):
        calls = []

        class Player(object):
            bgmPlaying = True

            def stopAndWait(self, **kwargs):
                calls.append(kwargs)

        class Interface(object):
            def getThemeMusicValue(self):
                return 50

        class PathMapping(object):
            mapping = {}

        for owner, name, value in ((player, 'PLAYER', Player()),
                                   (thememusic.pnUtil, 'INTERFACE', Interface()),
                                   (thememusic, 'pmm', PathMapping())):
            self.addCleanup(setattr, owner, name, getattr(owner, name))
            setattr(owner, name, value)

        thememusic.ThemeMusicMixin().playThemeMusic(None, "2", [], None, fade_fast=True)

        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].get('deferred'), "the fade would block the window from loading")
        self.assertTrue(calls[0].get('fade_fast'))


class BGMPlayer(player.PlexPlayer):
    """A real PlexPlayer with a theme playing, minus Kodi's side of it."""

    def __init__(self):
        player.PlexPlayer.__init__(self)
        self.playing = True
        self.startingVideoPlayback = False
        self.lastPlayWasBGM = True
        self.BGMTask = None
        self.bgmStarting = False
        self.bgmPlaying = True
        self.sessionID = "BGM1"
        self.handler = RecordingHandler(self, [None, 20, "1"], old_volume=55)

    def isPlaying(self):
        return self.playing

    isPlayingAudio = isPlaying

    def stop(self):
        self.playing = False


class ReenterSameShowTest(KodiTestCase):
    """Going back and straight into the same show again, while its theme is still being faded out."""

    def setUp(self):
        KodiTestCase.setUp(self)
        ENV.abort_requested = False
        self.player = BGMPlayer()
        self.queued = []
        for owner, name, value in ((player, 'PLAYER', self.player),
                                   (player.backgroundthread.BGThreader, 'addTask', self.queued.append)):
            self.addCleanup(setattr, owner, name, getattr(owner, name))
            setattr(owner, name, value)

    def openShow(self):
        started = []

        class Item(object):
            ratingKey = "1"
            theme = None
            locations = []
            server = None

        class Screen(thememusic.ThemeMusicMixin):
            wl_ref = None
            wl_item_children = []

            def playThemeMusic(self, *args, **kwargs):
                started.append(kwargs)

        Screen().themeMusicInit(Item())
        return started

    def fadingOut(self):
        real = threading.Thread
        self.addCleanup(setattr, player.threading, 'Thread', real)

        class HeldThread(object):
            def __init__(self, *args, **kwargs):
                pass

            def start(self):
                pass

        player.threading.Thread = HeldThread
        self.player.stopAndWait(fade=True, deferred=True)
        player.threading.Thread = real

    def test_a_playing_theme_is_left_alone(self):
        self.assertEqual(self.openShow(), [])
        self.player.playBackgroundMusic("theme.mp3", 20, "1")
        self.assertEqual(self.queued, [])
        self.assertTrue(self.player.playing)

    def test_a_theme_being_faded_out_is_started_again(self):
        self.fadingOut()
        self.assertEqual(self.openShow(), [{'fade_fast': True}])

        outgoing = self.player.handler
        realStop = self.player.stop

        def stop():
            realStop()
            outgoing.onPlayBackStopped(rm=False)

        self.player.stop = stop
        self.player.playBackgroundMusic("theme.mp3", 20, "1")

        self.assertEqual(len(self.queued), 1)
        self.assertIsNot(self.player.handler, outgoing)
        self.assertEqual(self.player.handler.oldVolume, 55)

    def test_a_pending_stop_event_reaches_the_outgoing_theme(self):
        # Kodi already stopped, but its event hasn't been delivered yet
        self.fadingOut()
        self.player.playing = False
        outgoing = self.player.handler
        real = player.util.MONITOR.waitFor
        self.addCleanup(setattr, player.util.MONITOR, 'waitFor', real)

        def waitFor(*args, **kwargs):
            if self.player.bgmPlaying:
                self.player.handler.onPlayBackStopped(rm=False)

        player.util.MONITOR.waitFor = waitFor
        self.player.playBackgroundMusic("theme.mp3", 20, "1")

        self.assertTrue(outgoing.abort)
        self.assertFalse(self.player.handler.abort, "the new theme must not take the old one's stop event")
        self.assertEqual(len(self.queued), 1)
