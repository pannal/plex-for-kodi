"""
DEBUG_LOG asks Kodi whether its debug log is on at most every few seconds.

With the add-on's own debug setting off, every DEBUG_LOG call asked Kodi
getCondVisibility('System.GetBool(debug.showloginfo)'), which waits for the GUI lock:
about 7.6 ms per call on a CoreELEC box, and a show screen open makes ~40 calls on the
UI thread. The answer only changes when the user flips Kodi's debug logging.
"""

from unittest.mock import patch

from lib import logging as pm4k_logging

from .base import KodiTestCase


class DebugLogCheckTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        pm4k_logging._kodiDebugCheckedAt = 0.0

    def test_many_calls_ask_kodi_once(self):
        with (
            patch.object(pm4k_logging.addonSettings, "debug", False),
            patch.object(pm4k_logging.xbmc, "getCondVisibility", return_value=False) as cond,
        ):
            for _ in range(100):
                pm4k_logging.DEBUG_LOG("x")
        self.assertEqual(cond.call_count, 1)

    def test_turning_kodi_debug_on_is_seen_after_the_interval(self):
        clock = [1000.0]
        with (
            patch.object(pm4k_logging.addonSettings, "debug", False),
            patch.object(pm4k_logging.time, "monotonic", side_effect=lambda: clock[0]),
            patch.object(pm4k_logging.xbmc, "getCondVisibility", return_value=False) as cond,
            patch.object(pm4k_logging, "log") as log,
        ):
            pm4k_logging.DEBUG_LOG("x")
            cond.return_value = True
            clock[0] += pm4k_logging.KODI_DEBUG_RECHECK + 0.1
            pm4k_logging.DEBUG_LOG("y")
        log.assert_called_once_with("y")

    def test_addon_debug_setting_logs_without_asking_kodi(self):
        with (
            patch.object(pm4k_logging.addonSettings, "debug", True),
            patch.object(pm4k_logging.xbmc, "getCondVisibility") as cond,
            patch.object(pm4k_logging, "log") as log,
        ):
            pm4k_logging.DEBUG_LOG("x")
        cond.assert_not_called()
        log.assert_called_once_with("x")
