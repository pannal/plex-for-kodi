"""
The Modern (2027) theme's colour panel keeps its dither however the box can draw it, and stops changing colour while the focus
moves: it changes once, crossfading, after the focus rests.

- Kodi that dithers textures itself (System.SupportsTextureDither): the small texture with the template's
  dither="true", nothing to bake.
- Otherwise, with Pillow: the dither baked into one full-size image once the focus rests - one plain draw instead of
  Kodi multiplying two textures over the whole screen on every frame.
- Neither: the template's diffuse, as before.
"""

import copy
import gc
import importlib.util
import os
import re
import shutil
import struct
import sys
import tempfile
import threading
import types
import unittest
import weakref
import zlib
from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from lib import panel_texture  # noqa: E402
from lib.templating import render  # noqa: E402
from lib.windows import kodigui  # noqa: E402

from .base import KodiTestCase, make_engine  # noqa: E402

SUPPORTS = 'System.SupportsTextureDither'
COLOURS = ('FF4A2C1E', 'FF0F1A2B', '', 'FF333333')
OTHER = ('FF101010', '', '', 'FF606060')
THIRD = ('FF202020', 'FF404040', '', '')


def pixels(path):
    """A panel PNG's texels as one bytes object of R, G, B."""
    with open(path, 'rb') as fp:
        data = fp.read()
    raw = zlib.decompress(data[data.index(b'IDAT') + 4:-16])
    width = struct.unpack('>I', data[16:20])[0]
    stride = 1 + 3 * width
    return b''.join(raw[i + 1:i + stride] for i in range(0, len(raw), stride))


class StateTestCase(KodiTestCase):
    """panel_texture's per-run state, fresh for each test, and its files in temp folders."""

    def setUp(self):
        super(StateTestCase, self).setUp()
        self.profile = self.mktemp()
        self.temp = self.mktemp()
        for name, value in (('_mode', None), ('_baked', panel_texture.collections.OrderedDict()),
                            ('_ditherImages', None), ('_bakeCount', 0), ('_bakeFolderReady', False)):
            patcher = mock.patch.object(panel_texture, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        for target, name, value in ((panel_texture.util, 'PROFILE', self.profile),
                                    (panel_texture.tempfile, 'tempdir', self.temp),
                                    (panel_texture, '_RAM_DIR', os.path.join(self.temp, 'no-ram-here'))):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        panel_texture._inUse.clear()

    def pillow(self, available):
        patcher = mock.patch.object(panel_texture, '_hasPillow', return_value=available)
        patcher.start()
        self.addCleanup(patcher.stop)


class ModeTest(StateTestCase):
    def test_kodi_that_dithers_textures_draws_the_dither_itself(self):
        ENV.cond_visibility[SUPPORTS] = True
        self.pillow(True)
        self.assertEqual(panel_texture.mode(), panel_texture.KODI)

    def test_pillow_bakes_it_where_kodi_cannot(self):
        self.pillow(True)
        self.assertEqual(panel_texture.mode(), panel_texture.BAKE)

    def test_otherwise_the_diffuse(self):
        self.pillow(False)
        self.assertEqual(panel_texture.mode(), panel_texture.CLASSIC)


class LiftTest(StateTestCase):
    def texels(self, mode):
        with mock.patch.object(panel_texture, 'mode', return_value=mode):
            return pixels(panel_texture.textureFor(COLOURS))

    def test_only_the_diffuse_needs_its_darkening_made_up(self):
        classic = self.texels(panel_texture.CLASSIC)
        for mode in (panel_texture.KODI, panel_texture.BAKE):
            plain = self.texels(mode)
            lit = [(p, c) for p, c in zip(plain, classic) if 40 <= p <= 200]
            self.assertTrue(lit, mode)
            for p, c in lit:
                self.assertAlmostEqual(c, p / panel_texture.DITHER_MEAN, delta=1.0, msg=mode)


class FakeImage(object):
    """Just enough of Pillow's Image for the bake: what it was made from, and the files it saved."""
    saved = []

    def __init__(self, mode, size, source=None):
        self.mode, self.size, self.source = mode, size, source

    def convert(self, mode):
        return FakeImage(mode, self.size, self.source)

    def load(self):
        pass

    def resize(self, size, method):
        return FakeImage(self.mode, size, self.source)

    def save(self, path, fmt):
        with open(path, 'wb') as fp:
            fp.write(b'BM' + repr(self.source).encode('utf-8'))
        FakeImage.saved.append((path, fmt))


def fake_pillow():
    image = types.ModuleType('PIL.Image')
    image.BILINEAR = 2
    image.open = lambda path: FakeImage('P', (1920, 1080), 'dither')
    image.new = lambda mode, size, colour=0: FakeImage(mode, size, 'black')
    image.frombytes = lambda mode, size, data: FakeImage(mode, size, data)
    image.composite = lambda a, b, mask: FakeImage('RGB', mask.size, a.source)
    pil = types.ModuleType('PIL')
    pil.Image = image
    return {'PIL': pil, 'PIL.Image': image}


class BakeTest(StateTestCase):
    def setUp(self):
        super(BakeTest, self).setUp()
        FakeImage.saved = []
        patcher = mock.patch.dict(sys.modules, fake_pillow())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_one_full_size_image_per_set_of_colours(self):
        path = panel_texture.bake(COLOURS)
        self.assertTrue(path.startswith(self.temp), path)
        self.assertTrue(path.endswith('.bmp'), path)
        self.assertTrue(os.path.exists(path))
        self.assertEqual([fmt for _, fmt in FakeImage.saved], ['BMP'])
        with open(path, 'rb') as fp:
            self.assertIn(repr(b''.join(panel_texture.grid(COLOURS))).encode('utf-8'), fp.read())
        self.assertEqual(panel_texture.bake(COLOURS), path)
        self.assertEqual(len(FakeImage.saved), 1)  # baked once
        self.assertNotEqual(panel_texture.bake(OTHER), path)

    def test_baked_into_ram_where_the_system_has_some(self):
        # Kodi's Python keeps its temp folder in Kodi's own: flash storage on CoreELEC
        ram = self.mktemp()
        with mock.patch.object(panel_texture, '_RAM_DIR', ram):
            self.assertTrue(panel_texture.bake(COLOURS).startswith(ram))

    def test_no_colours_nothing_to_bake(self):
        self.assertEqual(panel_texture.bake(('', '', '', '')), '')
        self.assertEqual(FakeImage.saved, [])

    def test_old_bakes_go_but_never_one_a_window_shows(self):
        window = kodigui.BaseWindow.__new__(kodigui.BaseWindow)
        shown = panel_texture.bake(COLOURS)
        panel_texture.showing(window, shown)
        made = [panel_texture.bake(('FF0000{0:02X}'.format(i), '', '', '')) for i in range(panel_texture.BAKE_KEEP + 3)]
        self.assertTrue(os.path.exists(shown))
        kept = [p for p in made if os.path.exists(p)]
        self.assertEqual(kept, made[-panel_texture.BAKE_KEEP:])

    def test_a_new_run_clears_the_last_ones(self):
        folder = os.path.dirname(panel_texture.bake(COLOURS))
        stale = os.path.join(folder, 'old-run.bmp')
        open(stale, 'wb').close()
        with mock.patch.object(panel_texture, '_bakeFolderReady', False), \
                mock.patch.object(panel_texture, '_baked', panel_texture.collections.OrderedDict()):
            panel_texture.bake(OTHER)
        self.assertFalse(os.path.exists(stale))

    def test_a_failed_bake_is_no_image(self):
        with mock.patch.object(sys.modules['PIL.Image'], 'open', side_effect=OSError('no dither')):
            self.assertEqual(panel_texture.bake(COLOURS), '')


@unittest.skipUnless(importlib.util.find_spec('PIL'), 'needs Pillow')
class RealPillowTest(StateTestCase):
    def test_the_bake_keeps_the_panels_brightness(self):
        from PIL import Image, ImageStat
        values = ('FF808080', 'FF808080', 'FF808080', 'FF808080')
        with mock.patch.object(panel_texture, 'mode', return_value=panel_texture.KODI):
            plain = panel_texture.textureFor(values)
        baked = Image.open(panel_texture.bake(values))
        self.assertEqual(baked.size, (1920, 1080))
        flat = Image.open(plain).convert('RGB').resize(baked.size, Image.BILINEAR)
        for b, f in zip(ImageStat.Stat(baked).mean, ImageStat.Stat(flat).mean):
            self.assertAlmostEqual(b, f, delta=1.0)
        self.assertGreater(ImageStat.Stat(baked.convert('L')).stddev[0], 1.0)  # grain, not flat


class Image(object):
    def __init__(self):
        self.images = []

    def setImage(self, path, useCache=True):
        self.images.append(path)


class FakeTimer(object):
    made = []

    def __init__(self, delay, fn, args=()):
        self.delay, self.fn, self.args = delay, fn, args
        self.cancelled = self.started = self.fired = False
        self.daemon = False
        FakeTimer.made.append(self)

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True

    def fire(self):
        self.fired = True
        self.fn(*self.args)


class RestTest(StateTestCase):
    def setUp(self):
        super(RestTest, self).setUp()
        FakeTimer.made = []
        for target, name, value in ((kodigui, 'themeShipsTemplates', mock.Mock(return_value=True)),
                                    (threading, 'Timer', FakeTimer),
                                    (panel_texture, 'textureFor', lambda v: 'small:' + '|'.join(v)),
                                    (panel_texture, 'bake', lambda v: 'baked:' + '|'.join(v))):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def window(self, mode):
        patcher = mock.patch.object(panel_texture, 'mode', return_value=mode)
        patcher.start()
        self.addCleanup(patcher.stop)
        win = kodigui.BaseWindow.__new__(kodigui.BaseWindow)
        win.started = True
        image = win.image = Image()
        win.getControl = lambda cid: image
        return win

    @staticmethod
    def corners(values):
        return dict(zip(kodigui.BaseWindow.PANEL_CORNERS, values))

    def live(self):
        return [t for t in FakeTimer.made if t.started and not t.cancelled and not t.fired]

    def test_the_first_colours_show_at_once(self):
        win = self.window(panel_texture.KODI)
        win._setPanelCorners(self.corners(COLOURS))
        self.assertEqual(win.image.images, ['small:' + '|'.join(COLOURS)])
        self.assertEqual(self.live(), [])

    def test_moving_on_waits_for_the_focus_to_rest(self):
        for mode in (panel_texture.KODI, panel_texture.CLASSIC):
            FakeTimer.made = []
            win = self.window(mode)
            win._setPanelCorners(self.corners(COLOURS))
            win._setPanelCorners(self.corners(OTHER))
            win._setPanelCorners(self.corners(THIRD))
            self.assertEqual(len(win.image.images), 1, mode)  # still the first
            live = self.live()
            self.assertEqual(len(live), 1, mode)
            self.assertAlmostEqual(live[0].delay, kodigui.BaseWindow.PANEL_REST)
            live[0].fire()
            self.assertEqual(win.image.images[1:], ['small:' + '|'.join(THIRD)], mode)

    def test_a_rest_for_colours_since_left_paints_nothing(self):
        win = self.window(panel_texture.KODI)
        win._setPanelCorners(self.corners(COLOURS))
        win._setPanelCorners(self.corners(OTHER))
        rest = self.live()[0]
        win._setPanelCorners(self.corners(THIRD))
        rest.fire()
        self.assertEqual(len(win.image.images), 1)

    def test_the_bake_replaces_a_stand_in_and_follows_each_rest(self):
        win = self.window(panel_texture.BAKE)
        win._setPanelCorners(self.corners(COLOURS))
        self.assertEqual(win.image.images, ['small:' + '|'.join(COLOURS)])
        first = self.live()
        self.assertEqual([t.delay for t in first], [0])  # baked straight away, not after a rest
        first[0].fire()
        self.assertEqual(win.image.images, ['small:' + '|'.join(COLOURS)])  # its fade-in not restarted
        self.live()[0].fire()
        self.assertEqual(win.image.images[-1], 'baked:' + '|'.join(COLOURS))
        win._setPanelCorners(self.corners(OTHER))
        self.assertEqual(len(win.image.images), 2)
        rest = self.live()
        self.assertEqual([t.delay for t in rest], [kodigui.BaseWindow.PANEL_REST])
        rest[0].fire()
        self.live()[0].fire()
        self.assertEqual(win.image.images[-1], 'baked:' + '|'.join(OTHER))

    def test_the_bake_follows_once_its_stand_in_has_crossfaded(self):
        # A crossfade between two bakes reads both full-screen images on every frame: on a 4K Mali-G52 it cost a
        # tenth of the frame rate on a slow scroll (2026-12-03). The small texture crossfades in first; the bake,
        # over the same colours, only fades the grain in.
        win = self.window(panel_texture.BAKE)
        win._setPanelCorners(self.corners(COLOURS))
        self.live()[0].fire()
        self.live()[0].fire()
        win._setPanelCorners(self.corners(OTHER))
        self.live()[0].fire()
        self.assertEqual(win.image.images[-1], 'small:' + '|'.join(OTHER))
        fade = self.live()
        self.assertEqual(len(fade), 1)
        self.assertAlmostEqual(fade[0].delay, kodigui.BaseWindow.PANEL_FADE, places=1)
        fade[0].fire()
        self.assertEqual(win.image.images[-1], 'baked:' + '|'.join(OTHER))

    def withoutCollections(self):
        """What follows shows a window freed by its last reference alone, as Kodi's are: no full collection."""
        gc.disable()
        self.addCleanup(gc.enable)

    def test_a_window_closed_while_its_panel_waits_goes_at_once(self):
        # Kodi leaves a Python window for the one it came from only once the object is freed. A rest timer holding
        # the window, kept by it (_panelTimer), freed it only with a full collection, long after it closed: the
        # library's grid went once its background had, and Kodi fell back to its own Home (2026-12-03).
        self.withoutCollections()
        for mode in (panel_texture.KODI, panel_texture.BAKE):
            FakeTimer.made = []
            win = self.window(mode)
            win._setPanelCorners(self.corners(COLOURS))
            win._setPanelCorners(self.corners(OTHER))
            rest = self.live()
            self.assertEqual(len(rest), 1, mode)
            closed = weakref.ref(win)
            del win
            self.assertIsNone(closed(), mode)
            rest[0].fire()  # paints nothing and starts nothing
            self.assertEqual(self.live(), [], mode)

    def test_a_window_closed_during_a_bake_goes_at_once(self):
        self.withoutCollections()
        win = self.window(panel_texture.BAKE)
        win._setPanelCorners(self.corners(COLOURS))
        held, closed, during = [win], weakref.ref(win), []
        del win

        def bake(values):
            held.clear()  # the window closes and is dropped while its bake runs (0.1 s)
            during.append(closed())
            return 'baked:' + '|'.join(values)

        with mock.patch.object(panel_texture, 'bake', bake):
            self.live()[0].fire()
        self.assertEqual(during, [None])
        self.assertEqual(self.live(), [])  # no fade-in for it

    def test_a_bake_for_colours_since_left_paints_nothing(self):
        win = self.window(panel_texture.BAKE)
        win._setPanelCorners(self.corners(COLOURS))
        win._setPanelCorners(self.corners(OTHER))
        self.live()[0].fire()
        fade = self.live()[0]
        win._setPanelCorners(self.corners(THIRD))
        self.assertTrue(fade.cancelled)
        fade.fire()  # a timer already running when cancelled
        self.assertNotIn('baked:' + '|'.join(OTHER), win.image.images)

    def test_the_wait_is_the_panels_own_fade(self):
        tpl = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'resources', 'skins', 'Main', '1080i',
                           'templates', 'themes', 'modern-2027', 'includes', 'background_panel.xml.tpl')
        with open(tpl) as f:
            fadetime = int(re.search(r'<fadetime>(\d+)</fadetime>', f.read()).group(1))
        self.assertAlmostEqual(kodigui.BaseWindow.PANEL_FADE, fadetime / 1000.0)

    def test_a_failed_bake_keeps_the_stand_in(self):
        win = self.window(panel_texture.BAKE)
        with mock.patch.object(panel_texture, 'bake', return_value=''):
            win._setPanelCorners(self.corners(COLOURS))
            self.live()[0].fire()
        self.assertEqual(win.image.images[-1], 'small:' + '|'.join(COLOURS))

    def test_no_colours_clear_it_at_once(self):
        win = self.window(panel_texture.KODI)
        win._setPanelCorners(self.corners(COLOURS))
        win._setPanelCorners(self.corners(OTHER))
        win._setPanelCorners({})
        self.assertEqual(win.image.images[-1], 'small:|||')
        self.assertEqual(self.live(), [])


class TemplateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from lib.templating.context import TEMPLATE_CONTEXTS
        from lib.templating.core import prepare_template_data

        cls.target = tempfile.mkdtemp(prefix='um4k-panel-')
        cls.engine = make_engine(cls.target)
        theme_dir = cls.engine.theme_dir('modern-2027')
        cls.engine.prepare_loader([cls.engine.custom_template_dir, theme_dir, cls.engine.template_dir])

        def texture(mode):
            context = copy.deepcopy(TEMPLATE_CONTEXTS)
            context['core']['panel_dither'] = mode
            xml = cls.engine.compile('script-plex-home.xml.tpl', prepare_template_data('modern-2027', context))
            control = 2110 if mode in (panel_texture.CLASSIC, panel_texture.BAKE) else 2109
            return ET.fromstring(xml).find(".//control[@id='{}']/texture".format(control))

        cls.texture = staticmethod(texture)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.target, ignore_errors=True)

    def test_only_the_diffuse_way_draws_through_the_dither_image(self):
        texture = self.texture(panel_texture.CLASSIC)
        self.assertEqual(texture.get('diffuse'), 'script.plex/masks/panel-dither.png')
        self.assertIsNone(texture.get('dither'))

    def test_otherwise_kodi_is_asked_to_dither(self):
        for mode in (panel_texture.KODI, panel_texture.BAKE):
            texture = self.texture(mode)
            self.assertIsNone(texture.get('diffuse'), mode)
            self.assertEqual(texture.get('dither'), 'true', mode)


class RenderTest(KodiTestCase):
    def test_templates_render_again_when_the_way_changes(self):
        settings = {'theme_version': render.THEME_VERSION, 'panel_dither': panel_texture.CLASSIC,
                    'last_resolution': 'x'.join(map(str, render.DISPLAY_RESOLUTION))}
        engine = mock.Mock(initialized=True, target_dir='/nowhere')
        engine.templates_for.return_value = []
        engine.loader.cache = {}
        with mock.patch.object(render, 'engine', engine), \
                mock.patch.object(render, 'getSetting', side_effect=lambda k, d=None: settings.get(k, d)), \
                mock.patch.object(render, 'setSetting', side_effect=settings.__setitem__), \
                mock.patch.object(render, 'fast_glob', return_value=[]), \
                mock.patch.object(render, 'ProgressDialog', mock.MagicMock()), \
                mock.patch.object(render.xbmcvfs, 'exists', return_value=False), \
                mock.patch.object(render.addonSettings, 'alwaysCompileTemplates', False), \
                mock.patch.object(render.addonSettings, 'cacheTemplates', True), \
                mock.patch.object(panel_texture, 'mode', return_value=panel_texture.CLASSIC):
            render.render_templates('modern-2027')
            self.assertFalse(engine.apply.called)
            with mock.patch.object(panel_texture, 'mode', return_value=panel_texture.KODI):
                render.render_templates('modern-2027')
        self.assertTrue(engine.apply.called)
        self.assertEqual(engine.context['core']['panel_dither'], panel_texture.KODI)
        self.assertEqual(settings['panel_dither'], panel_texture.KODI)
