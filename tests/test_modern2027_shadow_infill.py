"""
The Modern (2027) tiles' shadow plate (drop-shadow-directional.png, a 9-slice at border 24) has a fully transparent centre: drawn
with infill, Kodi still blends that centre over the whole tile on every frame, about three quarters of a poster's
shadow rectangle. infill="false" makes Kodi skip it (GUITexture::Render), which changes nothing on screen.
"""

import copy
import os
import tempfile
import xml.etree.ElementTree as ET

from PIL import Image

from .base import KodiTestCase, make_engine

SHADOW = 'script.plex/drop-shadow-directional.png'
MEDIA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'resources', 'skins', 'Main', 'media')


class ShadowInfillTest(KodiTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from lib.templating.context import TEMPLATE_CONTEXTS
        from lib.templating.core import prepare_template_data

        engine = make_engine(tempfile.mkdtemp(prefix='um4k-shadow-'))
        engine.prepare_loader([engine.custom_template_dir, engine.theme_dir('modern-2027'), engine.template_dir])
        data = prepare_template_data('modern-2027', copy.deepcopy(TEMPLATE_CONTEXTS))
        cls.windows = {name: ET.fromstring(engine.compile('script-plex-{0}.xml.tpl'.format(name), data))
                       for name in engine.templates_for('modern-2027')}

    def shadows(self):
        return [(name, texture) for name, root in self.windows.items()
                for texture in root.iter('texture') if (texture.text or '').strip() == SHADOW]

    def test_hub_art_is_inset_from_the_shadow_in_both_focus_states(self):
        home = self.windows['home']
        for tag in ('itemlayout', 'focusedlayout'):
            for shape in ('poster', 'square', 'ar16x9'):
                layout = next(n for n in home.iter(tag) if n.get('condition', '').endswith(',' + shape + ')'))
                parents = {child: parent for parent in layout.iter() for child in parent}

                def origin(texture):
                    x = y = 0
                    node = parents[texture]
                    while node is not layout:
                        x += float(node.findtext('posx', '0'))
                        y += float(node.findtext('posy', '0'))
                        node = parents[node]
                    return x, y

                shadow = next(t for t in layout.iter('texture') if t.text == SHADOW)
                art = next(t for t in layout.iter('texture') if t.get('diffuse') and 'Thumb' in (t.text or ''))
                x, y = origin(shadow)
                self.assertEqual(origin(art), (x + 3, y + 3), (tag, shape))

    def test_the_shadow_plate_never_draws_its_centre(self):
        shadows = self.shadows()
        self.assertTrue(shadows)
        self.assertEqual([name for name, texture in shadows
                          if texture.get('infill', '').lower() != 'false' or texture.get('border') != '24'], [])

    def test_the_centre_it_skips_is_transparent(self):
        image = Image.open(os.path.join(MEDIA, SHADOW)).convert('RGBA')
        width, height = image.size
        centre = image.getchannel('A').crop((24, 24, width - 24, height - 24))
        self.assertEqual(centre.getextrema()[1], 0)
