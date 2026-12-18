"""
The Modern (2027) player OSD's buttons (Previous, Next, Settings, Subtitles, VS10) draw their icon over the whole 70x70
button: Kodi's button control has no aspectratio of its own (GUIControlFactory), so a non-square icon is stretched.
Each icon is square, so its glyph keeps its shape, and the glyph shows at the size the button's pill is laid out
around (the 35 of Pre-play's buttons, script-plex-seek_dialog.xml.tpl) and inside that 54x51 pill.
"""

import copy
import os
import tempfile
import unittest
from xml.etree import ElementTree as ET

from PIL import Image

from tests import REPO_ROOT
from tests.base import make_engine

MEDIA = os.path.join(REPO_ROOT, 'resources', 'skins', 'Main', 'media')
BUTTONS = {'404': 'Previous', '409': 'Next', '403': 'Settings', '412': 'Subtitles', '413': 'VS10'}
PILL = (54, 51)


class OsdIconsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from lib.templating.context import TEMPLATE_CONTEXTS
        from lib.templating.core import prepare_template_data

        engine = make_engine(tempfile.mkdtemp(prefix='um4k-osd-icons-'))
        cls.windows = {}
        for theme in ('modern-2027', 'modern-2027-compact'):
            data = prepare_template_data(theme, copy.deepcopy(TEMPLATE_CONTEXTS))
            engine.prepare_loader([engine.custom_template_dir, engine.theme_dir('modern-2027'), engine.template_dir])
            cls.windows[theme] = ET.fromstring(engine.compile('script-plex-seek_dialog.xml.tpl', data))

    def drawn(self, theme, control_id):
        """The button's box, and its icons as Kodi draws them into it: (glyph width, glyph height, icon w/h)."""
        button = self.windows[theme].find(".//control[@id='{}']".format(control_id))
        box = (int(button.findtext('width')), int(button.findtext('height')))
        icons = []
        for tag in ('texturefocus', 'texturenofocus'):
            image = Image.open(os.path.join(MEDIA, button.findtext(tag))).convert('RGBA')
            left, top, right, bottom = image.getbbox()
            scale_x, scale_y = box[0] / image.width, box[1] / image.height
            icons.append(((right - left) * scale_x, (bottom - top) * scale_y, image.width / image.height))
        return box, icons

    def test_icons_keep_their_shape(self):
        for theme in self.windows:
            for control_id, name in BUTTONS.items():
                with self.subTest(theme=theme, button=name):
                    box, icons = self.drawn(theme, control_id)
                    for _, _, ratio in icons:
                        self.assertAlmostEqual(ratio, box[0] / box[1], places=2)

    def test_glyphs_fill_their_pill_as_laid_out(self):
        for theme in self.windows:
            for control_id, name in BUTTONS.items():
                with self.subTest(theme=theme, button=name):
                    _, icons = self.drawn(theme, control_id)
                    for width, height, _ in icons:
                        self.assertGreaterEqual(max(width, height), 33)
                        self.assertLessEqual(width, PILL[0] - 10)
                        self.assertLessEqual(height, PILL[1] - 8)


if __name__ == '__main__':
    unittest.main()
