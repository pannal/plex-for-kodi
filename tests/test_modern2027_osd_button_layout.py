"""
The Modern (2027) player OSD's buttons (Previous, Next, Settings, Subtitles, VS10) are laid out from the theme, not by
hand. Each is the action rows' button (theme.action_row: Pre-play's, Seasons', Episodes'), so it has Pre-play's box and
click area at any screen shape. Its pill and the row's spacing are theme.osd_row's (lib/templating/context.py).
Modern (2027) Compact inherits both, so its OSD is the same as Modern (2027)'s.
"""

import copy
import tempfile
import unittest
from xml.etree import ElementTree as ET

from tests.base import make_engine

SEEK = 'script-plex-seek_dialog.xml.tpl'
PRE_PLAY = 'script-plex-pre_play.xml.tpl'
BUTTONS = ('404', '409', '403', '412', '413')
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
    """The OSD's button row: each button's group box and pill (posx, posy, width, height), and the row's itemgap."""
    row = window.find(".//control[@id='400']")
    parents = {child: parent for parent in row.iter() for child in parent}
    buttons = {}
    for control_id in BUTTONS:
        group = parents[row.find(".//control[@id='{}']".format(control_id))]
        pill = group.find("control[@type='image']")
        buttons[control_id] = (
            tuple(float(group.findtext(tag)) for tag in ('width', 'height')),
            tuple(float(pill.findtext(tag)) for tag in ('posx', 'posy', 'width', 'height')),
        )
    return buttons, float(row.findtext('itemgap'))


def bigger_action_row(context):
    context['themes']['modern-2027']['action_row'] = {
        'buttons': dict(context['themes']['modern-2027']['action_row']['buttons'], width=80, height=80),
        'hitrect': {'x': 4, 'y': 4, 'w': 72, 'h': 72},
    }


def other_pills(context):
    context['themes']['modern-2027'].setdefault('osd_row', {}).update(
        {'pill': {'x': 9, 'y': 11, 'w': 62, 'h': 58}, 'itemgap': -8}
    )


class OsdButtonLayoutTest(unittest.TestCase):
    def assert_osd_buttons_are_pre_plays(self, edit=None):
        for shape, resolution in SHAPES.items():
            for theme in THEMES:
                with self.subTest(shape=shape, theme=theme):
                    expected = button_geometry(compile_window(PRE_PLAY, theme, edit, resolution), '302')
                    osd = compile_window(SEEK, theme, edit, resolution)
                    for control_id in BUTTONS:
                        self.assertEqual(button_geometry(osd, control_id), expected, control_id)
                    for control_id, (group, _) in osd_row(osd)[0].items():
                        self.assertEqual(group, expected[:2], control_id)

    def test_buttons_have_pre_plays_box_and_click_area(self):
        self.assert_osd_buttons_are_pre_plays()

    def test_buttons_follow_the_action_row_size(self):
        self.assert_osd_buttons_are_pre_plays(bigger_action_row)

    def test_pills_ten_apart_as_laid_out(self):
        for theme in THEMES:
            with self.subTest(theme=theme):
                buttons, itemgap = osd_row(compile_window(SEEK, theme))
                self.assertEqual(itemgap, -6)
                for control_id, (_, pill) in buttons.items():
                    self.assertEqual(pill, (8, 10, 54, 51), control_id)

    def test_pills_and_spacing_follow_the_theme(self):
        for theme in THEMES:
            with self.subTest(theme=theme):
                buttons, itemgap = osd_row(compile_window(SEEK, theme, other_pills))
                self.assertEqual(itemgap, -8)
                for control_id, (_, pill) in buttons.items():
                    self.assertEqual(pill, (9, 11, 62, 58), control_id)

    def test_compact_has_the_same_osd_row(self):
        for name, edit in (('default', None), ('bigger action row', bigger_action_row), ('other pills', other_pills)):
            with self.subTest(context=name):
                rows = [
                    ET.tostring(compile_window(SEEK, theme, edit).find(".//control[@id='400']")) for theme in THEMES
                ]
                self.assertEqual(rows[0], rows[1])


if __name__ == '__main__':
    unittest.main()
