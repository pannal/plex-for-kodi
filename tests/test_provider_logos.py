"""
The add-on names the server type in use with that type's own logos instead of Plex's: a server type that starts tells
the skin (Window(10000) script.plex.server_type), and every screen draws its logos from that - the wordmark by the
clock, the logo over the busy spinner and the start-up splash. Home's server icon (at the bottom of the Modern (2027) theme's
sidebar, in the header of PM4K's own themes) is the type's own too.
"""

import os
import xml.etree.ElementTree as ET
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True  # importing lib.windows starts lib.player's monitor thread otherwise

from PIL import Image  # noqa: E402

from lib import providers, util  # noqa: E402
from lib.kodi_util import GLOBAL_PROP_BASE  # noqa: E402
from lib.windows import home  # noqa: E402

from . import test_templates  # noqa: E402
from .base import MEDIA_DIR, KodiTestCase, make_engine  # noqa: E402

TYPES = ('plex', 'silo', 'jellyfin')
SERVER_TYPE = 'Window(10000).Property({0})'.format(GLOBAL_PROP_BASE.format('server_type'))
# each logo the skin draws by server type, as script.plex/<dir>/<type>.png
LOGO_DIRS = ('home', 'home/device', 'user_select', 'splash')
# Plex's own logos, which no screen may show whatever the server type
PLEX_LOGOS = ('script.plex/home/plex.png', 'script.plex/user_select/plex.png', 'script.plex/splash.png',
              'script.plex/splash/plex.png')


def homeProperties(server_type, server=True):
    """The properties Home's displayServerAndUser() sets for this server type; server=False: no server found."""
    if server_type is not None:
        util.setSetting('server_type', server_type)
    win = home.HomeWindow.__new__(home.HomeWindow)
    props = {}
    win.setProperty = props.__setitem__
    account = mock.Mock(title='Jordan', username='jordan', ID='1', thumb='')
    account.safeUserThumb.return_value = ''
    selected = mock.Mock(isSecure=True, isLocal=True) if server else None
    if selected is not None:
        selected.name = 'NAS'
    manager = mock.Mock(selectedServer=selected)
    with mock.patch.object(home.plexapp, 'ACCOUNT', account), \
            mock.patch.object(home.plexapp, 'SERVERMANAGER', manager):
        win.displayServerAndUser()
    return props


def logoImages(xml):
    """The window's image controls whose texture is a server type's logo."""
    return [c for c in ET.fromstring(xml).iter('control')
            if c.get('type') == 'image' and SERVER_TYPE in (c.findtext('texture') or '')]


class ServerIconTest(KodiTestCase):
    def test_the_server_icon_is_the_server_types_own(self):
        for server_type in TYPES:
            with self.subTest(server_type=server_type):
                self.assertEqual(homeProperties(server_type)['server.icon'],
                                 f'script.plex/home/device/{server_type}.png')

    def test_first_start_shows_plex(self):
        self.assertEqual(homeProperties(None)['server.icon'], 'script.plex/home/device/plex.png')

    def test_no_server_keeps_the_error_icon(self):
        self.assertEqual(homeProperties('jellyfin', server=False)['server.icon'], 'script.plex/home/device/error.png')

    def test_the_icons_have_plexs_shape(self):
        # the skin stretches the icon to Plex's slot, so another shape would come out squashed
        def ratio(server_type):
            with Image.open(os.path.join(MEDIA_DIR, f'script.plex/home/device/{server_type}.png')) as img:
                return img.width / img.height

        for server_type in ('silo', 'jellyfin'):
            with self.subTest(server_type=server_type):
                self.assertAlmostEqual(ratio(server_type), ratio('plex'), places=2)


class ServerTypeForTheSkinTest(KodiTestCase):
    def test_a_starting_server_type_tells_the_skin(self):
        with mock.patch('lib.plex.init', return_value=False), mock.patch.object(providers, 'load'):
            for server_type in ('silo', 'jellyfin', 'plex'):
                with self.subTest(server_type=server_type):
                    providers.init(server_type)
                    self.assertEqual(util.getGlobalProperty('server_type'), server_type)

    def test_every_server_type_ships_its_logos(self):
        missing = [f'{folder}/{server_type}.png' for server_type in TYPES for folder in LOGO_DIRS
                   if not os.path.exists(os.path.join(MEDIA_DIR, 'script.plex', folder, server_type + '.png'))]
        self.assertEqual(missing, [])


class ServerTypeLogoTemplateTest(KodiTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        import tempfile

        cls.rendered = {theme: test_templates.render_theme(make_engine(tempfile.mkdtemp()), theme)
                        for theme in test_templates.THEMES}

    def test_no_screen_shows_plexs_own_logos(self):
        shown = sorted(f'{theme}/{name}: {logo}' for theme, windows in self.rendered.items()
                       for name, xml in windows.items() for logo in PLEX_LOGOS if logo in xml)
        self.assertEqual(shown, [])

    def test_the_screens_that_showed_plexs_logos_show_the_server_types(self):
        for theme, windows in self.rendered.items():
            names = ('background', 'settings', 'pre_play', 'episodes', 'video_player', 'home', 'posters', 'squares')
            if theme not in ('modern-2027', 'modern-2027-compact'):
                names += ('user_select',)
            for name in names:
                with self.subTest(theme=theme, window=name):
                    self.assertTrue(logoImages(windows[name]))

    def test_clock_and_server_logo_have_no_backplate(self):
        for theme, windows in self.rendered.items():
            for name in ('home', 'posters', 'pre_play', 'episodes'):
                root = ET.fromstring(windows[name])
                group = next(group for group in root.iter('control')
                             if any(c.findtext('label') == '$INFO[System.Time]' for c in group.findall('control')))
                controls = group.findall('control')
                clock = next(i for i, c in enumerate(controls) if c.findtext('label') == '$INFO[System.Time]')
                shadows = [i for i, c in enumerate(controls) if c.findtext('texture') == 'script.plex/buttons/role-shadow.png']
                with self.subTest(theme=theme, window=name):
                    self.assertEqual(shadows, [])
                    if theme in ('modern-2027', 'modern-2027-compact'):
                        self.assertTrue(any(SERVER_TYPE in c.findtext('texture', '') for c in controls[clock + 1:]))

    def test_adaptive_wordmarks_keep_every_coloured_pixel_on_modern_home(self):
        for provider in TYPES:
            mask_path = 'script.plex/modern-2027/masks/{}-wordmark.png'.format(provider)
            with Image.open(os.path.join(MEDIA_DIR, mask_path)) as mask, \
                    Image.open(os.path.join(MEDIA_DIR, 'script.plex/home', provider + '.png')) as original:
                self.assertEqual(mask.size, original.size)
                for i, (r, g, b, alpha) in enumerate(original.convert('RGBA').getdata()):
                    if not alpha:
                        continue
                    x, y = i % original.width, i // original.width
                    # The Plex chevron interlocks with its X. The other marks are left of the lettering.
                    brand = r - b > 50 if provider == 'plex' else x < {'silo': 34, 'jellyfin': 64}[provider]
                    self.assertEqual(mask.getpixel((x, y)), 255 if brand else 0, (provider, x, y))
            for theme, windows in self.rendered.items():
                logos = [c for c in logoImages(windows['home']) if c.find('texture').get('diffuse') == mask_path]
                if theme in ('modern-2027', 'modern-2027-compact'):
                    self.assertEqual(len(logos), 1)
                    self.assertIn('String.IsEqual(Window.Property(wordmark.ink),black)', logos[0].findtext('visible'))
                    self.assertIn(',{})'.format(provider), logos[0].findtext('visible'))
                else:
                    self.assertFalse(logos)

    def test_logos_keep_their_shape(self):
        # Silo's and Jellyfin's are not Plex's shape: fit them into its box, don't stretch them
        for theme, windows in self.rendered.items():
            for name, xml in windows.items():
                for image in logoImages(xml):
                    with self.subTest(theme=theme, window=name, texture=image.findtext('texture')):
                        self.assertEqual(image.findtext('aspectratio'), 'keep')

    def test_start_up_logos_wait_for_a_server_type(self):
        # the splash and busy screens show before a server type starts: no logo until one has (no texture miss)
        for theme, windows in self.rendered.items():
            for image in logoImages(windows['background']):
                with self.subTest(theme=theme, texture=image.findtext('texture')):
                    self.assertIn(f'!String.IsEmpty({SERVER_TYPE})', image.findtext('visible') or '')
