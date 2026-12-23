"""
Kodi shows the icon that addon.xml's assets name. Kodi's add-on rules ask for a square PNG of 256x256 or 512x512
pixels with solid colours (https://kodi.wiki/view/Add-on_structure#icon.png); a larger image only adds download size
and texture memory.
"""

import os
import xml.etree.ElementTree as ET

from PIL import Image

from . import REPO_ROOT
from .base import KodiTestCase


class AddonIconTest(KodiTestCase):
    def icon(self):
        root = ET.parse(os.path.join(REPO_ROOT, "addon.xml")).getroot()
        return os.path.join(REPO_ROOT, root.find(".//assets/icon").text.strip())

    def test_icon_has_a_size_kodi_accepts(self):
        with Image.open(self.icon()) as image:
            self.assertEqual(image.format, "PNG")
            self.assertIn(image.size, ((256, 256), (512, 512)))

    def test_icon_has_no_transparency(self):
        with Image.open(self.icon()) as image:
            self.assertNotIn("A", image.getbands())
            self.assertNotIn("transparency", image.info)
