"""Static geometry of the Home and Recommended scrolling viewport."""

import copy
import tempfile
import xml.etree.ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True

from .base import KodiTestCase, make_engine  # noqa: E402


def render(theme, name):
    from lib.templating.context import TEMPLATE_CONTEXTS
    from lib.templating.core import prepare_template_data

    engine = make_engine(tempfile.mkdtemp(prefix='um4k-cover-'))
    engine.prepare_loader([engine.custom_template_dir] + engine.theme_dirs(theme) + [engine.template_dir])
    data = prepare_template_data(theme, copy.deepcopy(TEMPLATE_CONTEXTS))
    return ET.fromstring(engine.compile('script-plex-{0}.xml.tpl'.format(name), data))


class HubViewportTest(KodiTestCase):
    def test_rows_use_the_hero_baseline_without_a_clipping_parent(self):
        for theme, anchor in [('uno', 486), ('uno-compact', 396)]:
            with self.subTest(theme=theme):
                root = render(theme, 'home')
                parents = {child: parent for parent in root.iter() for child in parent}
                rows = root.find(".//control[@id='50']")
                self.assertEqual(rows.get('type'), 'group')
                self.assertEqual(int(rows.findtext('posy')), anchor)
                self.assertEqual(parents[rows].tag, 'controls')
                hero = root.find(".//control[@id='9100']")
                self.assertEqual(hero.find("control[@type='textbox']") is None, theme == 'uno-compact')
                for group in (rows, hero):
                    slides = [a.get('end') for a in group.findall('animation')
                              if 'hide.section_tabs' in a.get('condition', '')]
                    self.assertEqual(slides, ['0,-80'] if theme == 'uno-compact' else [])
                self.assertIsNone(root.find(".//control[@id='2119']"))
                for name in ('pre_play', 'episodes'):
                    self.assertTrue(any('Property(summary)' in c.findtext('label', '')
                                        for c in render(theme, name).iter('control')))


class LegacyLayoutTest(KodiTestCase):
    def test_all_legacy_themes_keep_their_home_settings_and_stream_controls(self):
        for theme in ('classic', 'modern', 'modern-colored', 'modern-dotted'):
            with self.subTest(theme=theme):
                root = render(theme, 'home')
                self.assertIsNotNone(root.find(".//control[@type='fixedlist'][@id='101']"))
                self.assertNotIn('hide.hub.summary', ET.tostring(root, encoding='unicode'))
                self.assertIn('String.IsEmpty(Window.Property(busy)) + !String.IsEmpty(Window.Property(loading.content))',
                              [v.text for v in root.iter('visible')])
                self.assertIsNotNone(render(theme, 'settings').find(".//control[@type='list'][@id='100']"))
                for name, source in [('pre_play', 'Window.Property'), ('episodes', 'Container(400).ListItem.Property')]:
                    detail = render(theme, name)
                    self.assertIsNone(detail.find(".//control[@id='7800']"))
                    for prop in ('audio', 'subtitles'):
                        label = '$INFO[{}({})]'.format(source, prop)
                        self.assertTrue(any(c.findtext('label') == label for c in detail.iter('control')))
        gem = render('uno', 'home')
        loader = next(c for c in gem.iter('control')
                      if c.findtext('visible') == '!String.IsEmpty(Window.Property(loading.content))')
        self.assertEqual(len([s for s in loader.iter('label') if '34020' in s.text or '34021' in s.text]), 2)
