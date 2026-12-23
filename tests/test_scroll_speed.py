"""Guardrail tests for readable text scroll speeds across Versions and menu templates."""

import xml.etree.ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True

from .base import KodiTestCase, make_engine  # noqa: E402


class ScrollSpeedTest(KodiTestCase):
    def _compile(self, theme):
        tmp = self.mktemp()
        eng = make_engine(tmp)
        eng.apply(theme, lambda *args: None)
        trees = {}
        for name in sorted(eng.templates_for(theme)):
            with open(f'{tmp}/script-plex-{name}.xml', encoding='utf-8') as fp:
                trees[name] = ET.fromstring(fp.read())
        return trees

    def test_no_template_uses_sluggish_scrollspeed_below_35(self):
        for theme in ('modern-2027', 'classic'):
            trees = self._compile(theme)
            slow = []
            for name, root in trees.items():
                for el in root.iter('scrollspeed'):
                    val = int((el.text or '0').strip())
                    if val < 35:
                        slow.append((theme, name, val))
            self.assertEqual(slow, [], f'Sluggish <scrollspeed> found: {slow}')

    def test_versions_picker_and_file_details_scroll_briskly(self):
        trees = self._compile('modern-2027')
        dlg = trees['settings_select_dialog']
        speeds = [int((el.text or '0').strip()) for el in dlg.iter('scrollspeed')]
        self.assertTrue(speeds)
        self.assertTrue(all(s >= 45 for s in speeds), f'Expected >=45 in settings_select_dialog, got {speeds}')

        file_box = next(c for c in dlg.iter('control') if c.get('id') == '323')
        auto = file_box.find('autoscroll')
        self.assertIsNotNone(auto)
        self.assertLessEqual(int(auto.get('delay')), 2500)
        self.assertLessEqual(int(auto.get('time')), 2000)
        self.assertLessEqual(int(auto.get('repeat')), 5000)
