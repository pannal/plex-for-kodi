"""
The Modern (2027) theme's colour panel: behind every screen, one small texture drawn from four corner colours - the server's
per-corner colours for the item's art (UltraBlurColors), toned down, or a stand-in hashed from the item when it has
none - with the item's art sharp in the hero box over it. A window whose template has no panel (PM4K's own) keeps
the blurred full-screen background.
"""

import os
import shutil
import struct
import tempfile
import threading
import zlib
from types import SimpleNamespace
from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from plexnet import audio, video  # noqa: E402
from lib import panel_texture  # noqa: E402
from lib import util  # noqa: E402
from lib.windows import kodigui, search, windowutils  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402

COLOURS = '<UltraBlurColors topLeft="4a2c1e" topRight="0f1a2b" bottomRight="ffffff" bottomLeft="202020"/>'


class Art(str):
    def asTranscodedImageURL(self, w, h, **kw):
        return '{0}@{1}x{2}/b{3}/o{4}'.format(self, w, h, kw.get('blur'), kw.get('opacity'))


class ColoursTest(KodiTestCase):
    def test_items_carry_their_colours(self):
        ensure_plex_interface()
        movie = video.Movie(ET.fromstring('<Video ratingKey="1" key="/library/metadata/1" type="movie">%s</Video>'
                                          % COLOURS))
        track = audio.Track(ET.fromstring('<Track ratingKey="2" key="/library/metadata/2">%s</Track>' % COLOURS))
        for item in (movie, track):
            self.assertEqual(item.ultraBlurColors['topLeft'], '4a2c1e')
        self.assertIsNone(video.Movie(ET.fromstring('<Video ratingKey="3" key="/k" type="movie"/>')).ultraBlurColors)

    def test_corners_toned_down(self):
        corners = util.backgroundPanelCorners({'topLeft': '4a2c1e', 'topRight': '0f1a2b', 'bottomRight': 'ffffff'})
        self.assertEqual(sorted(corners), ['bottomRight', 'topLeft', 'topRight'])
        self.assertEqual(corners['topRight'], 'FF0F1A2B')  # dark: as it is
        self.assertEqual(corners['bottomRight'][:2], 'FF')
        self.assertLess(int(corners['bottomRight'][2:4], 16), 0x80)  # white rolled well off

    def test_a_stand_in_for_an_item_without_colours(self):
        one = util.backgroundPanelCorners(None, seed='42')
        self.assertEqual(sorted(one), ['bottomLeft', 'bottomRight', 'topLeft', 'topRight'])
        self.assertEqual(one, util.backgroundPanelCorners(None, seed='42'))
        self.assertNotEqual(one, util.backgroundPanelCorners(None, seed='43'))
        self.assertEqual(util.backgroundPanelCorners(None), {})


class TextureTest(KodiTestCase):
    def setUp(self):
        self.profile = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.profile)
        patcher = mock.patch.object(util, 'PROFILE', self.profile)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_png_per_set_of_colours(self):
        values = ('FF4A2C1E', 'FF0F1A2B', '', 'FF333333')
        path = panel_texture.textureFor(values)
        self.assertTrue(path.startswith(os.path.join(self.profile, 'panel')))
        with open(path, 'rb') as fp:
            data = fp.read()
        self.assertEqual(data[:8], b'\x89PNG\r\n\x1a\n')
        self.assertEqual(struct.unpack('>II', data[16:24]), (panel_texture.GRID_WIDTH, panel_texture.GRID_HEIGHT))
        raw = zlib.decompress(data[data.index(b'IDAT') + 4:-16])
        self.assertEqual(len(raw), panel_texture.GRID_HEIGHT * (1 + 3 * panel_texture.GRID_WIDTH))
        self.assertEqual(panel_texture.textureFor(values), path)
        self.assertNotEqual(panel_texture.textureFor(('FF000001', '', '', '')), path)

    def test_no_colours_no_texture(self):
        self.assertEqual(panel_texture.textureFor(('', '', '', '')), '')


class DialogPanelTest(KodiTestCase):
    def test_a_dialog_paints_the_neutral_panel(self):
        dlg = search.SearchDialog.__new__(search.SearchDialog)
        dlg.started = True
        image = Image()
        dlg.getControl = lambda cid: image
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True), \
                mock.patch.object(panel_texture, 'mode', return_value=panel_texture.CLASSIC), \
                mock.patch.object(panel_texture, 'textureFor', side_effect=lambda v: 'tex:' + '|'.join(v)):
            dlg.setNeutralPanel()
        self.assertEqual(image.images, [('tex:' + '|'.join(dlg.NEUTRAL_PANEL_CORNERS[c] for c in dlg.PANEL_CORNERS),
                                         False)])


class ThemeTest(KodiTestCase):
    def test_only_a_theme_with_templates_of_its_own_has_the_panel(self):
        for theme, ships in (('modern-2027', True), ('modern', False), ('custom', False)):
            with mock.patch.object(util, 'getSetting', return_value=theme):
                self.assertIs(kodigui.themeShipsTemplates(), ships, theme)

    def test_pm4ks_themes_never_ask_a_window_for_the_modern2027_controls(self):
        window = mock.Mock()
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=False):
            self.assertFalse(windowutils.hasControl(window, 9001))
        window.getControl.assert_not_called()
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True):
            self.assertTrue(windowutils.hasControl(window, 9001))
        window.getControl.assert_called_once_with(9001)


class Image(object):
    def __init__(self):
        self.images = []

    def setImage(self, path, useCache=True):
        self.images.append((path, useCache))


class RestTimer(object):
    """threading.Timer that runs when the test lets the focus rest (PanelWindowTest.paint())."""
    pending = []

    def __init__(self, delay, fn, args=()):
        self.fn, self.args, self.daemon = fn, args, False

    def start(self):
        RestTimer.pending.append(self)

    def cancel(self):
        RestTimer.pending.remove(self)


class PanelWindowTest(KodiTestCase):
    def setUp(self):
        patcher = mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True)
        self.themed = patcher.start()
        self.addCleanup(patcher.stop)
        RestTimer.pending = []
        for target, name, value in ((threading, 'Timer', RestTimer),
                                    (panel_texture, 'mode', mock.Mock(return_value=panel_texture.CLASSIC))):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def window(self, panel=True, started=True):
        win = kodigui.BaseWindow.__new__(kodigui.BaseWindow)
        win.started = started
        win.width, win.height = 1920, 1080
        win.props = {}
        win.setProperty = lambda key, value: win.props.__setitem__(key, value)
        win.getProperty = lambda key: win.props.get(key, '')
        win.image = Image()
        win.asked = []

        def getControl(cid):
            win.asked.append(cid)
            if panel and cid == 2109:
                return win.image
            raise RuntimeError('Non-Existent Control %d' % cid)
        win.getControl = getControl
        return win

    def item(self, art='/art/1', colours=None, **values):
        values.setdefault('ratingKey', '1')
        data = dict(values, art=Art(art) if art else '')
        return SimpleNamespace(ultraBlurColors=colours, get=lambda key, default=None: data.get(key, default), **data)

    def paint(self, win, ds):
        """win's panel and hero art for ds, after the focus has rested on it."""
        with mock.patch.object(panel_texture, 'textureFor', side_effect=lambda v: 'tex:' + '|'.join(v)):
            result = win.updateBackgroundFrom(ds)
            while RestTimer.pending:
                timer = RestTimer.pending.pop(0)
                timer.fn(*timer.args)
            return result

    def test_the_panel_and_the_sharp_hero_art(self):
        win = self.window()
        self.paint(win, self.item(colours={'topLeft': '0f1a2b'}))
        self.assertEqual(win.image.images, [('tex:FF0F1A2B|||', False)])
        self.assertEqual(win.props['background'], '/art/1@1280x720/b0/o100')
        self.assertNotIn('background_static', win.props)

    def test_an_item_without_art_clears_the_hero_art(self):
        win = self.window()
        self.paint(win, self.item())
        self.paint(win, self.item(art=None, ratingKey='2'))
        self.assertEqual(win.props['background'], '')
        self.assertEqual(len(win.image.images), 2)  # the stand-in panels of items 1 and 2

    def test_the_same_colours_paint_once(self):
        win = self.window()
        self.paint(win, self.item(colours={'topLeft': '0f1a2b'}))
        self.paint(win, self.item(colours={'topLeft': '0f1a2b'}, art='/art/2'))
        self.assertEqual(len(win.image.images), 1)
        self.assertEqual(win.props['background'], '/art/2@1280x720/b0/o100')

    def test_painted_once_the_window_has_loaded(self):
        win = self.window(started=False)
        with mock.patch.object(panel_texture, 'textureFor', side_effect=lambda v: 'tex:' + '|'.join(v)):
            win.updatePanelFrom(self.item(colours={'topLeft': '0f1a2b'}))
        self.assertEqual(win.image.images, [])
        win.started = True
        win.repaintPanel()
        self.assertEqual(win.image.images, [('tex:FF0F1A2B|||', False)])

    def test_pm4ks_template_keeps_the_blurred_background(self):
        win = self.window(panel=False)
        ds = self.item(colours={'topLeft': '0f1a2b'})
        with mock.patch.object(kodigui, 'LAST_BG_URL', None), \
                mock.patch.object(util.addonSettings, 'dbgCrossfade', True):
            self.paint(win, ds)
        pm4k = util.backgroundFromArt(ds.art, width=1920, height=1080)
        self.assertEqual(win.image.images, [])
        self.assertEqual(win.props['background'], pm4k)
        self.assertEqual(win.props['background_static'], pm4k)
        self.assertNotIn('/b0/o100', pm4k)

    def test_pm4ks_themes_never_ask_for_the_panel(self):
        self.themed.return_value = False
        win = self.window()
        with mock.patch.object(kodigui, 'LAST_BG_URL', None):
            self.paint(win, self.item())
        self.assertEqual(win.asked, [])
        self.assertEqual(win.image.images, [])

    def test_off_with_dynamic_backgrounds(self):
        win = self.window()
        with mock.patch.object(util.addonSettings, 'dynamicBackgrounds', False):
            self.paint(win, self.item(colours={'topLeft': '0f1a2b'}))
        self.assertEqual(win.image.images, [])
        self.assertNotIn('background', win.props)
