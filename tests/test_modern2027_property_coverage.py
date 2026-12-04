"""
The Modern (2027) theme's progress tracker: every window or list item property a Modern (2027) template reads (and PM4K's own templates
don't) is set somewhere in lib/. KNOWN_UNSET lists those Plex Uno's code sets and the port hasn't reached yet; it may
only shrink - a property ported is taken off it, and nothing new may join it.
"""

import os
import re

from . import REPO_ROOT
from .base import KodiTestCase

TEMPLATES = os.path.join(REPO_ROOT, 'resources', 'skins', 'Main', '1080i', 'templates')
MODERN2027 = os.path.join(TEMPLATES, 'themes', 'modern-2027')
PROPERTY = re.compile(r'(?:Window(?:\([^)]*\))?|ListItem|ListItemAbsolute\(\d+\)|ListItemNoWrap\([^)]*\))\.Property\('
                      r'([A-Za-z0-9_.]+)\)')

KNOWN_UNSET = frozenset((
    'album.artist',
    'album.meta',
    'art.type',
    'cover.url',
    'edition',
    'has.results',
    'hero.no_art',
    'hide.section_tabs',
    'is.active',
    'is.more',
    'is.offline',
    'is.skip.children.card',
    'no.hubs',
    'no_hero_art',
    'playing.here',
    'playlist.meta',
    'playlist.mixed',
    'playlist.subtitle',
    'playlist.thumb.fallback',
    'popular.playing.here',
    'popular_tracks.header',
    'restore.item',
    'row.focused',
    'script.plex.nav_hidden',
    'script.plex.sidebar_focus',
    'script.plex.sort.alpha',
    'search.multi',
    'search.note',
    'server.unavailable',
    'sort.icon',
    'track.album',
    'track.artist',
    'track.title',
))


def read_all(folder, skip=None):
    texts = []
    for root, _dirs, files in os.walk(folder):
        if skip and skip in root:
            continue
        for name in files:
            with open(os.path.join(root, name), encoding='utf-8', errors='replace') as fp:
                texts.append(fp.read())
    return texts


def is_set(name, code):
    base = name[len('script.plex.'):] if name.startswith('script.plex.') else name
    if any(re.search(r"""['"]%s['"]""" % re.escape(n), code) for n in {name, base}):
        return True
    numbered = re.match(r'([A-Za-z_.]+?)\.?\d+$', base)  # hub.400: set as 'hub.' + id
    return bool(numbered and re.search(r"""['"]%s""" % re.escape(numbered.group(1)), code))


class Modern2027PropertyCoverageTest(KodiTestCase):
    def unset(self):
        pm4k = set()
        for text in read_all(TEMPLATES, skip=os.sep + 'themes'):
            pm4k.update(PROPERTY.findall(text))
        modern2027 = set()
        for text in read_all(MODERN2027):
            modern2027.update(n for n in PROPERTY.findall(text) if '{' not in n and n.strip('.'))  # not a comment's (...)
        code = '\n'.join(t for t in read_all(os.path.join(REPO_ROOT, 'lib'), skip='_included_packages'))
        return {n for n in modern2027 - pm4k if not is_set(n, code)}

    def test_nothing_new_is_left_unset(self):
        self.assertEqual(set(), self.unset() - KNOWN_UNSET)

    def test_ported_properties_leave_the_list(self):
        self.assertEqual(set(), KNOWN_UNSET - self.unset())
