"""
The uno Home draws its colour panel twice: the panel itself (2109) and its copy in the cover over the hub rows (2119,
script-plex-home.xml.tpl's header). Each crossfades to the next colours by itself (its <fadetime>). Set with one
setImage() call each, the two could start that fade a frame apart, and for the length of the fade the cover's lower
edge showed as a line across the screen (seen on the box 0.38 s after a move, 2026-12-03). Home's two copies now read
their texture from one global property, which a single setProperty() call changes for both in the same frame.
"""

import copy
import tempfile
import threading
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import panel_texture, util  # noqa: E402
from lib.kodi_util import GLOBAL_PROP_BASE  # noqa: E402
from lib.windows import home, kodigui  # noqa: E402

from .base import KodiTestCase, make_engine  # noqa: E402

PANEL_IDS = ('2109', '2119')


def render(theme, name):
    from lib.templating.context import TEMPLATE_CONTEXTS
    from lib.templating.core import prepare_template_data

    engine = make_engine(tempfile.mkdtemp(prefix='um4k-panel-'))
    theme_dir = engine.theme_dir(theme)
    engine.prepare_loader([engine.custom_template_dir] + ([theme_dir] if theme_dir else []) + [engine.template_dir])
    data = prepare_template_data(theme, copy.deepcopy(TEMPLATE_CONTEXTS))
    return ET.fromstring(engine.compile('script-plex-{0}.xml.tpl'.format(name), data))


def panel_textures(root):
    return {control.get('id'): (control.find('texture').text or '').strip()
            for control in root.iter('control') if control.get('id') in PANEL_IDS}


class PanelTemplateTest(KodiTestCase):
    def test_both_copies_on_home_read_one_texture(self):
        textures = panel_textures(render('uno', 'home'))
        self.assertEqual(sorted(textures), list(PANEL_IDS))
        self.assertEqual(set(textures.values()), {'$INFO[Window(10000).Property({0})]'.format(GLOBAL_PROP_BASE.format('home_panel'))})

    def test_other_screens_keep_the_texture_python_sets_on_the_control(self):
        self.assertEqual(panel_textures(render('uno', 'pre_play')), {'2109': ''})


class Recorder(object):
    def __init__(self):
        self.images = []

    def setImage(self, path, useCache=True):
        self.images.append(path)


class Timer(object):
    """threading.Timer that runs when the test lets the focus rest (HomePanelTest.rest())."""
    pending = []

    def __init__(self, delay, fn, args=()):
        self.fn, self.args, self.daemon = fn, args, False

    def start(self):
        Timer.pending.append(self)

    def cancel(self):
        Timer.pending.remove(self)


class HomePanelTest(KodiTestCase):
    def setUp(self):
        for target, name, value in ((kodigui, 'themeShipsTemplates', mock.Mock(return_value=True)),
                                    (threading, 'Timer', Timer),
                                    (panel_texture, 'mode', mock.Mock(return_value=panel_texture.CLASSIC)),
                                    (panel_texture, 'textureFor', lambda values: 'tex:' + '|'.join(values))):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        Timer.pending = []
        ENV.window_props[10000].pop(GLOBAL_PROP_BASE.format('home_panel'), None)

    def rest(self):
        while Timer.pending:
            timer = Timer.pending.pop(0)
            timer.fn(*timer.args)

    def window(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.started = True
        win.controls = {2109: Recorder(), 2119: Recorder()}

        def getControl(cid):
            if cid in win.controls:
                return win.controls[cid]
            raise RuntimeError('Non-Existent Control %d' % cid)
        win.getControl = getControl
        return win

    def test_one_call_changes_both_copies(self):
        win = self.window()
        for key, colour in (('1', '0f1a2b'), ('2', '4a2c1e')):
            data = {'ratingKey': key}
            win.updatePanelFrom(SimpleNamespace(ultraBlurColors={'topLeft': colour}, get=data.get))
            self.rest()
            corner = util.backgroundPanelCorners({'topLeft': colour})['topLeft']
            self.assertEqual(ENV.window_props[10000][GLOBAL_PROP_BASE.format('home_panel')], 'tex:{0}|||'.format(corner))
        self.assertEqual([control.images for control in win.controls.values()], [[], []])
