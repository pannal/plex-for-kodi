"""
Kodi 22's regenerated bindings (Python 3.14) reject a Kodi class's __init__ called on a subclass directly
(xbmc.Monitor.__init__(self), reported by jellyfin-kodi #1235): the add-on's subclasses of Kodi's classes initialise
them through super() instead, which every Kodi handles.
"""

import os
import re

from . import REPO_ROOT
from .base import KodiTestCase

DIRECT = re.compile(r'\b(?:xbmc|xbmcgui)\.[A-Z]\w*\.__init__\(')


class KodiBaseInitTest(KodiTestCase):
    def test_no_kodi_base_init_called_directly(self):
        found = []
        for folder, _dirs, files in os.walk(os.path.join(REPO_ROOT, 'lib')):
            if '_included_packages' in folder:
                continue
            for name in files:
                if name.endswith('.py'):
                    path = os.path.join(folder, name)
                    with open(path, encoding='utf-8') as fp:
                        for number, line in enumerate(fp, 1):
                            if DIRECT.search(line):
                                found.append('%s:%d' % (os.path.relpath(path, REPO_ROOT), number))
        self.assertEqual([], found)
