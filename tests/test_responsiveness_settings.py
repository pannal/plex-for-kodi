"""
Settings > User Interface's Increase responsiveness toggles, for every server type: one turns off the colour panel's
crossfade, the other its dithering, so the background costs less to draw. Both off by default.
"""

import copy
import shutil
import tempfile
import unittest
from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from lib import panel_texture, providers  # noqa: E402
from lib.templating import render  # noqa: E402
from lib.windows import settings  # noqa: E402

from .base import KodiTestCase, make_engine  # noqa: E402

TOGGLES = ('ui_no_crossfade', 'ui_no_dither')


class SettingsTest(KodiTestCase):
    def test_both_toggles_in_user_interface_off_by_default_for_every_server_type(self):
        ui = {s.ID: s for s in settings.Settings.SETTINGS['ui'][1]}
        for toggle in TOGGLES:
            with self.subTest(toggle=toggle):
                self.assertIsInstance(ui[toggle], settings.BoolSetting)
                self.assertIs(ui[toggle].default, False)
                self.assertTrue(ui[toggle].isThemeRelevant)  # the screens render again with it
                for provider in providers._PROVIDERS.values():
                    self.assertNotIn(toggle, provider.hiddenSettings, provider.id)


class DitherModeTest(KodiTestCase):
    def test_no_dithering_wins_over_what_the_box_can_do(self):
        with mock.patch.object(panel_texture, '_mode', panel_texture.BAKE), \
                mock.patch.object(panel_texture.util, 'getSetting',
                                  side_effect=lambda key, default=None: key == 'ui_no_dither'):
            self.assertEqual(panel_texture.mode(), panel_texture.NONE)
        with mock.patch.object(panel_texture, '_mode', panel_texture.BAKE), \
                mock.patch.object(panel_texture.util, 'getSetting', side_effect=lambda key, default=None: default):
            self.assertEqual(panel_texture.mode(), panel_texture.BAKE)


class TemplateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from lib.templating.context import TEMPLATE_CONTEXTS
        from lib.templating.core import prepare_template_data

        cls.target = tempfile.mkdtemp(prefix='um4k-responsive-')
        engine = make_engine(cls.target)
        engine.prepare_loader([engine.custom_template_dir, engine.theme_dir('modern-2027'), engine.template_dir])

        def panel(**core):
            context = copy.deepcopy(TEMPLATE_CONTEXTS)
            context['core'].update(core)
            xml = engine.compile('script-plex-home.xml.tpl', prepare_template_data('modern-2027', context))
            root = ET.fromstring(xml)
            return next(c for c in root.iter('control') if c.get('id') in ('2109', '2110'))

        cls.panel = staticmethod(panel)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.target, ignore_errors=True)

    def test_crossfade_by_default_none_when_turned_off(self):
        self.assertEqual(self.panel().get('id'), '2110')
        self.assertIsNone(self.panel().find('fadetime'))
        self.assertEqual(self.panel(panel_dither=panel_texture.KODI).findtext('fadetime'), '200')
        baked = self.panel(panel_dither=panel_texture.BAKE)  # steps like the classic dither, the bake after them
        self.assertEqual(baked.get('id'), '2110')
        self.assertIsNone(baked.find('fadetime'))
        self.assertEqual(self.panel(panel_crossfade=False).get('id'), '2109')
        self.assertIsNone(self.panel(panel_crossfade=False).find('fadetime'))

    def test_no_dithering_draws_the_panel_plain(self):
        texture = self.panel(panel_dither=panel_texture.NONE).find('texture')
        self.assertIsNone(texture.get('diffuse'))
        self.assertIsNone(texture.get('dither'))


class RenderTest(KodiTestCase):
    def test_the_crossfade_setting_reaches_the_templates(self):
        for value in (False, True):
            settings_ = {'ui_no_crossfade': value}
            engine = mock.Mock(initialized=True, target_dir='/nowhere')
            engine.templates_for.return_value = []
            engine.loader.cache = {}
            with self.subTest(no_crossfade=value), \
                    mock.patch.object(render, 'engine', engine), \
                    mock.patch.object(render, 'getSetting', side_effect=lambda k, d=None: settings_.get(k, d)), \
                    mock.patch.object(render, 'setSetting'), \
                    mock.patch.object(render, 'fast_glob', return_value=[]), \
                    mock.patch.object(render, 'ProgressDialog', mock.MagicMock()), \
                    mock.patch.object(render.xbmcvfs, 'exists', return_value=False), \
                    mock.patch.object(panel_texture, 'mode', return_value=panel_texture.KODI):
                render.render_templates('modern-2027', force=True)
                self.assertIs(engine.context['core']['panel_crossfade'], not value)
