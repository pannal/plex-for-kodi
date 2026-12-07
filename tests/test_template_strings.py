"""
Every string a template names ($ADDON[<add-on> <id>]) exists in en_gb's strings.po: a missing one shows an empty label
(the Modern (2027) theme's pre-play button pills once did).
"""

import os
import re

from . import REPO_ROOT
from .base import LANGUAGE_DIR, KodiTestCase

TEMPLATES = os.path.join(REPO_ROOT, 'resources', 'skins', 'Main', '1080i', 'templates')


class TemplateStringsTest(KodiTestCase):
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
