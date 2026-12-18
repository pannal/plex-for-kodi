# coding=utf-8
"""Shared base class and helpers for the PM4K suite."""

from __future__ import absolute_import

from io import open

import copy
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import xbmc
import xbmcplugin
from kodienv import ENV

from . import FIXTURES_ROOT, REPO_ROOT

TEMPLATE_DIR = os.path.join(REPO_ROOT, "resources", "skins", "Main", "1080i", "templates")
MEDIA_DIR = os.path.join(REPO_ROOT, "resources", "skins", "Main", "media")
LANGUAGE_DIR = os.path.join(REPO_ROOT, "resources", "language")


def fixture(*parts):
    """Read a file from tests/fixtures/ as text."""
    with open(os.path.join(FIXTURES_ROOT, *parts), "r", encoding="utf-8") as fp:
        return fp.read()


def ensure_plex_interface():
    """
    Install PM4K's real plexnet interface.

    plexnet reaches back into the host app through util.INTERFACE for
    preferences, globals and logging. Importing plexapp installs a
    DumbInterface placeholder, so "already set" is not the same as "set to
    PM4K's" - always import lib.plex, which is what registers the real one.
    Using it rather than a fake means the plexnet tests exercise the same
    preference plumbing the addon uses.
    """
    import lib.plex  # noqa: F401
    from plexnet import util as pnUtil
    return pnUtil.INTERFACE


class Key:
    """A fake Kodi Action: carries an id, compares equal to it and answers getId()."""

    def __init__(self, action_id):
        self.action_id = action_id

    def __eq__(self, other):
        return self.action_id == other

    def getId(self):
        return self.action_id


class Server(object):
    """A Plex server stand-in for items built from XML: an identity and no image transcoding."""
    uuid = 'server-a'
    name = 'Animal'

    def getImageTranscodeURL(self, path, width, height, **extras):
        return ''


class Modern2027TestCase(object):
    """Mixed into a KodiTestCase for the Modern (2027) theme: the screens' template probes (windowutils.hasControl(), the colour
    panel) ask their window only under a theme with templates of its own."""

    def setUp(self):
        super(Modern2027TestCase, self).setUp()
        from lib.windows import kodigui

        patcher = mock.patch.object(kodigui, "themeShipsTemplates", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)


class KodiTestCase(unittest.TestCase):
    """
    Resets every piece of stub state between tests.

    Caveat worth remembering: PM4K snapshots a lot of Kodi state into module
    level constants at import time (util.timeFormat, util.DISPLAY_RESOLUTION,
    cache.CACHE_SIZE, ...). Those are *not* rolled back by resetting ENV, so
    prefer calling the function under test over asserting on a constant.
    """

    def setUp(self):
        ENV.reset()
        state_file = os.path.join(ENV.addon_data_dir, "version_state.json")
        if os.path.isfile(state_file):
            os.remove(state_file)
        xbmc.Player.playing = False
        xbmc.Player.playing_video = False
        xbmc.Player.playing_audio = False
        xbmc.Player.playing_file = ""
        xbmc.Player.time = 0.0
        xbmc.Player.total_time = 0.0
        xbmc.Player.calls = []
        xbmc.PlayList.lists = {}
        del xbmcplugin.DIRECTORY_ITEMS[:]
        self._tempdirs = []
        # The Modern (2027) colour panel's dither the classic way (lib/panel_texture.py) unless a test picks another: with
        # Pillow installed it would bake, on timer threads, into the real temp folder
        panel = sys.modules.get('lib.panel_texture')
        if panel is not None:
            patcher = mock.patch.object(panel, '_mode', panel.CLASSIC)
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        for path in getattr(self, "_tempdirs", []):
            shutil.rmtree(path, ignore_errors=True)

    def patch(self, obj, name, value):
        """mock.patch.object(obj, name, value) for the rest of the test."""
        patcher = mock.patch.object(obj, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def mktemp(self, *parts):
        """A temp directory removed again in tearDown."""
        path = tempfile.mkdtemp(prefix="pm4k-case-")
        self._tempdirs.append(path)
        if parts:
            path = os.path.join(path, *parts)
            os.makedirs(path)
        return path


def make_engine(target_dir, template_dir=TEMPLATE_DIR, custom_template_dir=None, context=None):
    """
    A TemplateEngine writing into `target_dir` instead of into the repo.

    The addon's own render_templates() targets the installed addon directory,
    which for a test checkout is the working tree - rendering through it would
    litter resources/skins/Main/1080i with generated XML. Drive the engine
    directly instead.
    """
    from lib.templating.context import TEMPLATE_CONTEXTS
    from lib.templating.core import TemplateEngine

    engine = TemplateEngine()
    engine.init(target_dir, template_dir, custom_template_dir or os.path.join(target_dir, "custom"))
    engine.context = copy.deepcopy(TEMPLATE_CONTEXTS if context is None else context)
    engine.debug_log = lambda *args, **kwargs: None
    return engine
