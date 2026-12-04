"""
The add-on finds itself by its own ID, never by a written-out "script.plexmod".

Kodi commands that start, stop or restore the add-on, the restore notification's
sender check and the skin's string lookups all name the running add-on. Written out
as "script.plexmod", a copy installed under another ID (beside PM4K, for testing)
would start, stop or read strings from PM4K instead of itself.
"""

import copy
import os
import re
import shutil
import tempfile
import unittest

from tests import REPO_ROOT
from kodienv import ENV
from tests.base import KodiTestCase, make_engine

# PM4K's own update channel downloads and unpacks script.plexmod by name on purpose
EXEMPT = {os.path.join("lib", "updater.py"), os.path.join("lib", "update_checker.py")}
KODI_COMMAND = re.compile(
    r"(RunScript|StopScript|RunAddon|NotifyAll)\(\s*['\"]?script\.plexmod\b|"
    r"sender\s*==\s*['\"]script\.plexmod['\"]|format\(\s*['\"]script\.plexmod['\"]"
)
# a log call whose message names the stock add-on instead of the running one
LOG_NAMES_STOCK_ID = re.compile(r"\b(log|LOG|DEBUG_LOG|ERROR|log_error|service_log)\(\s*['\"][^'\"]*script\.plexmod\b")


def python_sources():
    yield from ("default.py", "plugin.py", "service.py", "screensaver.py")
    for root, _dirs, files in os.walk(os.path.join(REPO_ROOT, "lib")):
        if "_included_packages" in root:
            continue
        for name in files:
            if name.endswith(".py"):
                yield os.path.relpath(os.path.join(root, name), REPO_ROOT)


class AddonIdTest(unittest.TestCase):
    def test_kodi_commands_name_the_running_addon(self):
        found = []
        for rel in python_sources():
            if rel in EXEMPT:
                continue
            with open(os.path.join(REPO_ROOT, rel), encoding="utf-8") as fp:
                for no, line in enumerate(fp, 1):
                    if KODI_COMMAND.search(line):
                        found.append(f"{rel}:{no}: {line.strip()}")
        self.assertEqual(found, [])

    def test_templates_read_strings_and_files_from_the_running_addon(self):
        from lib.templating.context import TEMPLATE_CONTEXTS

        context = copy.deepcopy(TEMPLATE_CONTEXTS)
        context["core"]["addon_id"] = "script.um4k"
        target = tempfile.mkdtemp(prefix="um4k-addon-id-")
        try:
            engine = make_engine(target, context=context)
            engine.apply("modern-colored", lambda *args: None)
            wrong, right = [], 0
            for name in os.listdir(target):
                if not name.endswith(".xml"):
                    continue
                with open(os.path.join(target, name), encoding="utf-8") as fp:
                    text = fp.read()
                if "$ADDON[script.plexmod " in text or "addon_data/script.plexmod/" in text:
                    wrong.append(name)
                right += text.count("$ADDON[script.um4k ")
            self.assertEqual(wrong, [])
            self.assertGreater(right, 0)
        finally:
            shutil.rmtree(target, ignore_errors=True)

    def test_addon_installs_under_its_own_id_beside_pm4k(self):
        """
        Kodi keys an add-on by its ID. Shipped as "script.plexmod", UM4K would replace PM4K on install and PM4K's
        updates would replace UM4K, so the two could never sit side by side.
        """
        with open(os.path.join(REPO_ROOT, "addon.xml"), encoding="utf-8") as fp:
            match = re.search(r'<addon\s+id="([^"]+)"', fp.read())
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1), "script.unimod")


class LogPrefixTest(KodiTestCase):
    """
    Kodi's log is shared by every add-on. With PM4K installed beside this copy, a line that says "script.plexmod"
    could have come from either, so every line names the add-on that wrote it.
    """

    def test_log_lines_name_the_running_addon(self):
        from lib.logging import LOG, log_error, service_log

        LOG("probe {0}", "one")
        try:
            raise ValueError("boom")
        except ValueError:
            log_error("probe two", hide_tb=True)
            log_error("probe three")
        service_log("probe four")

        self.assertTrue(ENV.logged("script.unimod: probe one"))
        self.assertTrue(ENV.logged("script.unimod: ERROR: probe two - boom"))
        self.assertTrue(ENV.logged("script.unimod: ERROR: probe three"))
        self.assertTrue(ENV.logged("script.unimod/Updater: probe four"))
        self.assertEqual([msg for msg, _level in ENV.log_lines if "script.plexmod" in msg], [])

    def test_no_log_message_names_the_stock_addon(self):
        found = []
        for rel in python_sources():
            with open(os.path.join(REPO_ROOT, rel), encoding="utf-8") as fp:
                for no, line in enumerate(fp, 1):
                    if LOG_NAMES_STOCK_ID.search(line):
                        found.append(f"{rel}:{no}: {line.strip()}")
        self.assertEqual(found, [])
