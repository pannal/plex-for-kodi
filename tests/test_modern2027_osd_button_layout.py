"""
The Modern (2027) player OSD's inline buttons (Previous, Pause/Play, Next, VS10, Subtitles, Settings)
are laid out from theme.osd_row (lib/templating/context.py): all six share one uniform 42x42 box at
1080i with tight 3px cluster spacing, borderless idle state, and a neutral translucent bordered focus
pill (E03A3A40 fill + 1px 3DFFFFFF border). Modern (2027) Compact inherits the same definition.
"""

import copy
import tempfile
import unittest
from xml.etree import ElementTree as ET

from tests.base import make_engine

SEEK = 'script-plex-seek_dialog.xml.tpl'
BUTTONS = ('404', '406', '409', '413', '412', '403')
CLUSTERS = ('450', '460')
THEMES = ('modern-2027', 'modern-2027-compact')
SHAPES = {'16:9': None, '16:10': (1920, 1200)}


def compile_window(name, theme, edit=None, resolution=None):
    """The compiled window for theme; edit(context) may change the theme definitions first."""
    from lib.templating.context import TEMPLATE_CONTEXTS
    from lib.templating.core import prepare_template_data

    context = copy.deepcopy(TEMPLATE_CONTEXTS)
    if edit:
        edit(context)
    if resolution:
        context['core']['resolution'] = resolution
        context['core']['needs_scaling'] = True
    engine = make_engine(tempfile.mkdtemp(prefix='um4k-osd-layout-'))
    engine.prepare_loader([engine.custom_template_dir, engine.theme_dir('modern-2027'), engine.template_dir])
    return ET.fromstring(engine.compile(name, prepare_template_data(theme, context)))


def button_geometry(window, control_id):
    """A button's (width, height, hitrect x, y, w, h)."""
    button = window.find(".//control[@id='{}']".format(control_id))
    hitrect = button.find('hitrect')
    return tuple(float(button.findtext(tag)) for tag in ('width', 'height')) + tuple(
        float(hitrect.get(key)) for key in 'xywh'
    )


def osd_row(window):
    """The OSD's inline button bar: each button's group box and focus pill layers, and cluster itemgaps."""
    row = window.find(".//control[@id='400']")
    parents = {child: parent for parent in row.iter() for child in parent}
    buttons = {}
    for control_id in BUTTONS:
        group = parents[row.find(".//control[@id='{}']".format(control_id))]
        images = group.findall("control[@type='image']")
        pills = [
            (
                img.findtext('visible'),
                tuple(float(img.findtext(tag)) for tag in ('posx', 'posy', 'width', 'height')),
                img.findtext('texture'),
                img.findtext('colordiffuse'),
            )
            for img in images
        ]
        buttons[control_id] = (
            tuple(float(group.findtext(tag)) for tag in ('width', 'height')),
            pills,
        )
    gaps = [float(row.find(".//control[@id='{}']".format(cid)).findtext('itemgap')) for cid in CLUSTERS]
    return buttons, gaps


def custom_osd_row(context):
    context['themes']['modern-2027'].setdefault('osd_row', {}).update(
        {
            'buttons': {'width': 46, 'height': 46},
            'hitrect': {'x': 1, 'y': 1, 'w': 44, 'h': 44},
            'pill': {'x': 1, 'y': 1, 'w': 44, 'h': 44},
            'itemgap': 2,
        }
    )


class OsdButtonLayoutTest(unittest.TestCase):
    def test_all_six_buttons_share_uniform_box_and_borderless_idle_focus_pill(self):
        for shape, resolution in SHAPES.items():
            for theme in THEMES:
                with self.subTest(shape=shape, theme=theme):
                    osd = compile_window(SEEK, theme, resolution=resolution)
                    buttons, gaps = osd_row(osd)
                    self.assertEqual(gaps, [3.0, 3.0])
                    ref_geom = button_geometry(osd, '404')
                    if resolution is None:
                        self.assertEqual(ref_geom, (42.0, 42.0, 0.0, 0.0, 42.0, 42.0))
                    for control_id in BUTTONS:
                        self.assertEqual(button_geometry(osd, control_id), ref_geom, control_id)
                        group, pills = buttons[control_id]
                        self.assertEqual(group, ref_geom[:2], control_id)
                        self.assertEqual(len(pills), 2, control_id)
                        # Both pill layers are hidden at rest (borderless idle state) and shown only on focus
                        focus_cond = 'Control.HasFocus({})'.format(control_id)
                        self.assertEqual(pills[0][0], focus_cond)
                        self.assertEqual(pills[0][2], 'script.plex/menu/row-focus-10.png')
                        self.assertEqual(pills[0][3], 'E03A3A40')
                        self.assertEqual(pills[1][0], focus_cond)
                        self.assertEqual(pills[1][2], 'script.plex/menu/row-border-10.png')
                        self.assertEqual(pills[1][3], '55FFFFFF')
                        btn = osd.find(".//control[@id='{}']".format(control_id))
                        self.assertEqual(btn.find('texturefocus').get('colordiffuse'), 'FFFFFFFF', control_id)
                        self.assertEqual(btn.find('texturenofocus').get('colordiffuse'), 'E6FFFFFF', control_id)

    def test_buttons_pills_and_spacing_follow_the_theme(self):
        for theme in THEMES:
            with self.subTest(theme=theme):
                osd = compile_window(SEEK, theme, custom_osd_row)
                buttons, gaps = osd_row(osd)
                self.assertEqual(gaps, [2.0, 2.0])
                for control_id in BUTTONS:
                    self.assertEqual(button_geometry(osd, control_id), (46.0, 46.0, 1.0, 1.0, 44.0, 44.0), control_id)
                    _, pills = buttons[control_id]
                    self.assertEqual(pills[0][1], (1.0, 1.0, 44.0, 44.0), control_id)
                    self.assertEqual(pills[1][1], (1.0, 1.0, 44.0, 44.0), control_id)

    def test_compact_has_the_same_osd_row(self):
        for name, edit in (('default', None), ('custom osd row', custom_osd_row)):
            with self.subTest(context=name):
                rows = [
                    ET.tostring(compile_window(SEEK, theme, edit).find(".//control[@id='400']")) for theme in THEMES
                ]
                self.assertEqual(rows[0], rows[1])


if __name__ == '__main__':
    unittest.main()
