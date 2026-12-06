"""
Every string a template names ($ADDON[<add-on> <id>]) exists in en_gb's strings.po: a missing one shows an empty label
(the uno theme's pre-play button pills once did).
"""

import os
import re
import xml.etree.ElementTree as ET

from . import REPO_ROOT
from .base import LANGUAGE_DIR, KodiTestCase, make_engine

TEMPLATES = os.path.join(REPO_ROOT, 'resources', 'skins', 'Main', '1080i', 'templates')


class TemplateStringsTest(KodiTestCase):
    def test_gem_windows_render_valid_addon_strings(self):
        target = self.mktemp()
        engine = make_engine(target)
        # A renamed installation must also look up its own labels.
        engine.context['core']['addon_id'] = 'script.gemtest'
        engine.apply('uno', lambda *args: None)
        with open(os.path.join(LANGUAGE_DIR, 'resource.language.en_gb', 'strings.po'), encoding='utf-8') as fp:
            known = set(re.findall(r'msgctxt "#(\d+)"', fp.read()))

        for name in engine.templates_for('uno'):
            root = ET.parse(os.path.join(target, 'script-plex-{}.xml'.format(name)))
            with self.subTest(window=name):
                for text in root.getroot().itertext():
                    for lookup in text.split('$ADDON[')[1:]:
                        match = re.match(r'script\.gemtest ([0-9]+)\]', lookup)
                        self.assertIsNotNone(match, text)
                        self.assertIn(match.group(1), known)
                if name == 'episodes':
                    resume = root.find(".//control[@id='3188']/label")
                    self.assertEqual(resume.text, '$ADDON[script.gemtest 32316] $INFO[Window.Property(play.episode)]'
                                     ' • $INFO[Container(400).ListItem.Property(resume.timeleft)]')

    def test_every_template_string_exists(self):
        with open(os.path.join(LANGUAGE_DIR, 'resource.language.en_gb', 'strings.po'), encoding='utf-8') as fp:
            known = set(re.findall(r'msgctxt "#(\d+)"', fp.read()))
        missing = {}
        for folder, _dirs, files in os.walk(TEMPLATES):
            for name in files:
                with open(os.path.join(folder, name), encoding='utf-8') as fp:
                    for string_id in re.findall(r'core\.addon_id \}\} (\d+)\]', fp.read()):
                        if string_id not in known:
                            missing.setdefault(string_id, []).append(os.path.relpath(os.path.join(folder, name), TEMPLATES))
        self.assertEqual({}, missing)
