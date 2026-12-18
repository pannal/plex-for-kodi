"""
default.py owns the add-on's start. The single-instance lock in Kodi's temp folder decides who runs; the Home window's
session flags (running, started, waiting_for_start) only tell a launch that lost the lock what to do. Flags left behind
by a run that died must not stop the next start, and a launch that loses the lock says why in the log.
"""

import logging
import os
import runpy
import sys
import tempfile
import types
from unittest import mock

from kodienv import ENV
from tendo_singleton import SingleInstance

import lib
import lib.logging  # default.py's imports, loaded before the test patches sys.modules
from lib.kodi_util import ADDON_ID, INSTANCE_LOCK_NAME, translatePath
from lib.properties import getGlobalProperty, setGlobalProperty
from tests import REPO_ROOT
from tests.base import KodiTestCase

DEFAULT_PY = os.path.join(REPO_ROOT, "default.py")
FLAGS = ("running", "started", "waiting_for_start")


class StartFlagsTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.started = []
        fake_main = types.ModuleType("lib.main")
        fake_main.main = lambda: self.started.append(getGlobalProperty("started"))
        tendo_logger = logging.getLogger("tendo.singleton")
        for patcher in (
            mock.patch.dict(sys.modules, {"lib.main": fake_main}),
            mock.patch.object(lib, "main", fake_main, create=True),
            mock.patch.object(sys, "argv", [DEFAULT_PY]),
            # default.py points tempfile at Kodi's temp folder and adds a log handler
            mock.patch.object(tempfile, "tempdir", tempfile.tempdir),
            mock.patch.object(tendo_logger, "handlers", list(tendo_logger.handlers)),
            mock.patch.object(tendo_logger, "level", tendo_logger.level),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def launch(self):
        runpy.run_path(DEFAULT_PY, run_name="__main__")

    def hold_start_lock(self):
        # default.py's own lock file: Kodi's temp folder, the script's path and the add-on's lock name
        tempfile.tempdir = translatePath("special://temp/")
        return SingleInstance(INSTANCE_LOCK_NAME)

    def test_flags_left_by_a_dead_run_do_not_block_the_next_start(self):
        for flag in FLAGS:
            setGlobalProperty(flag, "1")
        self.launch()
        self.assertEqual(self.started, ["1"])
        self.assertEqual([getGlobalProperty(flag) for flag in FLAGS], ["", "", ""])
        self.assertFalse(ENV.builtin_called("RESTORE"))

    def test_a_second_launch_restores_the_running_session(self):
        setGlobalProperty("running", "1")
        with self.hold_start_lock():
            self.launch()
        self.assertEqual(self.started, [])
        self.assertTrue(ENV.builtin_called(f"NotifyAll({ADDON_ID},RESTORE"))
        self.assertEqual(getGlobalProperty("running"), "1")

    def test_a_second_launch_ends_the_auto_start_delay(self):
        setGlobalProperty("waiting_for_start", "1")
        with self.hold_start_lock():
            self.launch()
        self.assertEqual(self.started, [])
        self.assertEqual(getGlobalProperty("waiting_for_start"), "")
        self.assertFalse(ENV.builtin_called("RESTORE"))

    def test_a_launch_that_loses_the_lock_logs_why(self):
        with self.hold_start_lock():
            self.launch()
        self.assertEqual(self.started, [])
        self.assertFalse(ENV.builtin_called("RESTORE"))
        self.assertTrue(
            ENV.logged(
                f"Main: {ADDON_ID}: Another instance is starting or stopping, exiting"
            )
        )
