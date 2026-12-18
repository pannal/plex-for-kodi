"""
A white square drawn through a static mask (texture script.plex/white-square.png, diffuse=<mask>) is the mask itself:
the square is opaque white, so white x mask = mask. Kodi draws a diffuse with a second texture sample and the
two-texture shader on every frame; drawing the mask as the texture takes one. The swap keeps the picture where the mask
was already stretched over the control: no aspectratio, or scale with scalediffuse="false" (scaling a white square crops
nothing visible). A plain <aspectratio>scale</aspectratio> crops the mask by the square's shape, so that one stays.
"""

import copy
import os
import tempfile
import xml.etree.ElementTree as ET

from PIL import Image

from .base import KodiTestCase, make_engine

WHITE = 'script.plex/white-square.png'
MEDIA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'resources', 'skins', 'Main', 'media')


def render_all(theme):
    from lib.templating.context import TEMPLATE_CONTEXTS
    from lib.templating.core import prepare_template_data

    engine = make_engine(tempfile.mkdtemp(prefix='um4k-masks-'))
    theme_dir = engine.theme_dir(theme)
    engine.prepare_loader([engine.custom_template_dir] + ([theme_dir] if theme_dir else []) + [engine.template_dir])
    data = prepare_template_data(theme, copy.deepcopy(TEMPLATE_CONTEXTS))
    return {name: ET.fromstring(engine.compile('script-plex-{0}.xml.tpl'.format(name), data))
            for name in engine.templates_for(theme)}


class StaticMaskTest(KodiTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.windows = {}
        for theme in ('modern-2027', 'modern-colored'):
            for name, root in render_all(theme).items():
                cls.windows['{0}/{1}'.format(theme, name)] = root

    def test_a_masked_white_square_is_drawn_as_its_mask(self):
        masked = []
        for name, root in self.windows.items():
            for control in root.iter('control'):
                texture = control.find('texture')
                if texture is None or (texture.text or '').strip() != WHITE or not texture.get('diffuse'):
                    continue
                aspect = control.find('aspectratio')
                cropped = (aspect is not None and (aspect.text or '').strip() == 'scale'
                           and aspect.get('scalediffuse', 'true').lower() != 'false')
                if not cropped:
                    masked.append((name, texture.get('diffuse')))
        self.assertEqual(masked, [])

    def test_the_square_is_opaque_white(self):
        image = Image.open(os.path.join(MEDIA, WHITE)).convert('RGBA')
        self.assertEqual(image.getextrema(), ((255, 255),) * 4)
