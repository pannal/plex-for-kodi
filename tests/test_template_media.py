"""
Every image a template names by path (script.plex/...) ships in the skin's media folder: a missing one draws nothing.
"""

import os
import re

from . import REPO_ROOT
from .base import KodiTestCase

SKIN = os.path.join(REPO_ROOT, 'resources', 'skins', 'Main')
TEMPLATES = os.path.join(SKIN, '1080i', 'templates')
MEDIA = os.path.join(SKIN, 'media')
PATH = re.compile(r'(?<![\w$\[])(script\.plex/[\w./-]+\.(?:png|jpg|gif))')


class TemplateMediaTest(KodiTestCase):
    def test_every_named_image_ships(self):
        missing = {}
        for folder, _dirs, files in os.walk(TEMPLATES):
            for name in files:
                with open(os.path.join(folder, name), encoding='utf-8') as fp:
                    text = fp.read()
                for path in set(PATH.findall(text)):
                    if not os.path.isfile(os.path.join(MEDIA, path)):
                        missing.setdefault(path, []).append(os.path.relpath(os.path.join(folder, name), TEMPLATES))
        self.assertEqual({}, missing)
