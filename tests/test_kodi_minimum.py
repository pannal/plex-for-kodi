"""
UM4K needs Kodi 21 (Omega) or newer: addon.xml imports xbmc.gui 5.17.0, Kodi 21's GUI API, so Kodi 19 and 20 won't
install it. xbmc.python can't say so: Kodi 20 and 21 both report 3.0.1.
"""

import os
import xml.etree.ElementTree as ET

from . import REPO_ROOT
from .base import KodiTestCase


class KodiMinimumTest(KodiTestCase):
    def imports(self):
        root = ET.parse(os.path.join(REPO_ROOT, 'addon.xml')).getroot()
        return {i.get('addon'): i.get('version') for i in root.iter('import')}

    def test_needs_kodi_21s_gui_api(self):
        self.assertEqual(self.imports().get('xbmc.gui'), '5.17.0')

    def test_python_api_import_stays(self):
        self.assertEqual(self.imports().get('xbmc.python'), '3.0.0')
