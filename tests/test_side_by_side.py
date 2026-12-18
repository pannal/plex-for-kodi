"""
Side-by-side isolation between the stock PM4K add-on (script.plexmod) and any renamed test copy (e.g. script.unimod).
Kodi shares three things between installed copies unless a renamed copy keeps its own: the start lock in Kodi's temp
folder, the Home window's global properties, and the self-updater, which installs PM4K's own script.plexmod release.
The stock ID keeps the old names, so PM4K itself behaves as before.
"""

import os
import shutil
import tempfile
from unittest import mock

import xbmc
from kodienv import ENV

ENV.abort_requested = True
from lib import kodi_util, service_runner  # noqa: E402

from tests import REPO_ROOT  # noqa: E402
from tests.base import KodiTestCase, make_engine  # noqa: E402

STOCK_PROP = "Window(10000).Property(script.plex.{0})"
RENAMED_PROP = "Window(10000).Property(script.unimod.{0})"


class StartLockTest(KodiTestCase):
    def test_a_renamed_copy_takes_its_own_start_lock(self):
        from tendo_singleton import SingleInstance

        self.assertEqual(kodi_util.ADDON_ID, "script.plexmod")
        self.assertEqual(kodi_util.INSTANCE_LOCK_NAME, "pm4k")
        renamed = SingleInstance(kodi_util.instanceLockName("script.unimod")).lockfile
        stock = SingleInstance(kodi_util.instanceLockName("script.plexmod")).lockfile
        self.assertNotEqual(renamed, stock)

    def test_a_second_invocation_in_kodis_process_waits_for_the_owner(self):
        from tendo_singleton import SingleInstance, SingleInstanceException

        with tempfile.TemporaryDirectory() as directory:
            lock = os.path.join(directory, 'addon.lock')
            with SingleInstance(lockfile=lock):
                with self.assertRaises(SingleInstanceException), SingleInstance(lockfile=lock):
                    self.fail('Duplicate launch acquired the start lock')
            with SingleInstance(lockfile=lock):
                self.assertTrue(os.path.isfile(lock))

    def test_the_stock_addon_keeps_its_lock_name(self):
        self.assertEqual(kodi_util.instanceLockName("script.plexmod"), "pm4k")

    def test_default_py_starts_under_the_copys_own_lock(self):
        with open(os.path.join(REPO_ROOT, "default.py"), encoding="utf-8") as fp:
            source = fp.read()
        self.assertNotIn('SingleInstance("pm4k")', source)
        self.assertIn("SingleInstance(INSTANCE_LOCK_NAME)", source)


class GlobalPropertiesTest(KodiTestCase):
    def test_global_properties_live_under_the_running_addons_prefix(self):
        from lib.properties import getGlobalProperty, setGlobalProperty

        setGlobalProperty("probe", "one")
        self.assertEqual(xbmc.getInfoLabel(STOCK_PROP.format("probe")), "one")
        self.assertEqual(xbmc.getInfoLabel(RENAMED_PROP.format("probe")), "")
        self.assertEqual(getGlobalProperty("probe"), "one")

    def test_renamed_copy_properties_use_its_own_prefix(self):
        self.assertEqual(kodi_util.globalPropPrefix("script.unimod"), "script.unimod")
        self.assertEqual(kodi_util.serviceProp("service.started", "script.unimod"), "service.started.script.unimod")
        self.assertEqual(kodi_util.serviceProp("service.started", "script.plexmod"), "service.started")

    def test_the_scoped_global_property_uses_the_running_addons_prefix(self):
        from lib.windows import kodigui

        with kodigui.GlobalProperty("probe_scope"):
            self.assertEqual(xbmc.getInfoLabel(STOCK_PROP.format("probe_scope")), "1")
            self.assertEqual(xbmc.getInfoLabel(RENAMED_PROP.format("probe_scope")), "")
        self.assertEqual(xbmc.getInfoLabel(STOCK_PROP.format("probe_scope")), "")

    def test_the_stock_addon_keeps_script_plex(self):
        self.assertEqual(kodi_util.globalPropPrefix("script.plexmod"), "script.plex")

    def test_rendered_skin_files_read_the_running_addons_properties(self):
        target = tempfile.mkdtemp(prefix="um4k-props-")
        try:
            engine = make_engine(target)
            engine.apply("modern-colored", lambda *args: None)
            stock, renamed = 0, []
            for name in os.listdir(target):
                if not name.endswith(".xml"):
                    continue
                with open(os.path.join(target, name), encoding="utf-8") as fp:
                    text = fp.read()
                if "Window(10000).Property(script.unimod." in text:
                    renamed.append(name)
                stock += text.count("Window(10000).Property(script.plex.")
            self.assertEqual(renamed, [])
            self.assertGreater(stock, 0)
        finally:
            shutil.rmtree(target, ignore_errors=True)


class UpdaterTest(KodiTestCase):
    def test_a_renamed_copy_never_runs_pm4ks_updater(self):
        settings = {"auto_update_check": "true", "update_check_startup": "true"}
        calls = []

        def update_loop():
            calls.append(True)
            ENV.abort_requested = True

        ENV.abort_requested = False
        try:
            with mock.patch.object(service_runner, "lo", mock.Mock()), \
                    mock.patch.object(service_runner.ku, "UPDATER_ENABLED", False), \
                    mock.patch.object(service_runner.ku, "FROM_KODI_REPOSITORY", False), \
                    mock.patch.object(service_runner.ku.ADDON, "getSetting", side_effect=lambda key: settings.get(key, "")), \
                    mock.patch.object(service_runner.uc, "update_loop", side_effect=update_loop):
                service_runner.main(restarting_service=True)
        finally:
            ENV.abort_requested = True
        self.assertEqual(calls, [])

    def test_only_the_stock_addon_from_github_updates_itself(self):
        self.assertFalse(kodi_util.updaterEnabled("script.unimod", from_kodi_repository=False))
        self.assertFalse(kodi_util.updaterEnabled("script.plexmod", from_kodi_repository=True))
        self.assertTrue(kodi_util.updaterEnabled("script.plexmod", from_kodi_repository=False))
