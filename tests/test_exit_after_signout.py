"""
On exit, PM4K opens Kodi's add-on browser and backs out of it at once (ensure_lastused), to keep the add-on first in
Kodi's recent list. The two builtins aren't synchronised: after a sign-out and sign-in Kodi is slow enough that the
Back lands before the browser opens, which then stays up loading over a black screen. After a sign-out, exit skips it.
lib.main is imported in a fresh interpreter: importing it sets up the add-on's start-up state.
"""

import subprocess
import sys
import unittest

from tests import REPO_ROOT

CODE = """
import os, sys, traceback
import tests
from unittest import mock
from kodienv import ENV
ENV.abort_requested = True
try:
    from lib import main
    calls = []
    setting = lambda key, default=None: key == 'ensure_lastused' or default
    with mock.patch.object(main, 'updateLastUsedAddon', lambda: calls.append('lastused')), \\
            mock.patch.object(main.util, 'getSetting', setting), \\
            mock.patch.object(main.util, 'setSetting', lambda *a, **k: None), \\
            mock.patch.object(main.plexapp, 'ACCOUNT', mock.Mock(), create=True):
        main.realExit()
        assert calls == ['lastused'], calls
        main.signout()
        main.realExit()
        assert calls == ['lastused'], calls
except BaseException:
    traceback.print_exc()
    sys.stderr.flush()
    os._exit(1)
os._exit(0)
"""


class ExitAfterSignOutTest(unittest.TestCase):
    def test_exit_after_a_sign_out_leaves_the_addon_browser_alone(self):
        result = subprocess.run([sys.executable, '-B', '-c', CODE], cwd=REPO_ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
