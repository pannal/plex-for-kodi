"""
The server type in use tells the skin which provider logo to show with the clock, busy spinner and Home's server
details. All themes show the same UM4K artwork on the start-up splash.
"""

import os
import xml.etree.ElementTree as ET
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True  # importing lib.windows starts lib.player's monitor thread otherwise

from PIL import Image  # noqa: E402

from lib import providers, util  # noqa: E402
from lib.windows import home  # noqa: E402

from . import test_templates  # noqa: E402
from .base import MEDIA_DIR, KodiTestCase, make_engine  # noqa: E402

TYPES = ('plex', 'silo', 'jellyfin')
SERVER_TYPE = 'Window(10000).Property(script.plex.server_type)'
# each logo the skin draws by server type, as script.plex/<dir>/<type>.png
LOGO_DIRS = ('home', 'home/device', 'user_select')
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
            names = ('background', 'settings', 'pre_play', 'episodes', 'video_player')
            if theme != 'uno':  # the uno theme's Home and user select have no wordmark
                names += ('home', 'user_select', 'posters', 'squares')
            for name in names:
                with self.subTest(theme=theme, window=name):
                    self.assertTrue(logoImages(windows[name]))

    def test_logos_keep_their_shape(self):
        # Silo's and Jellyfin's are not Plex's shape: fit them into its box, don't stretch them
        for theme, windows in self.rendered.items():
            for name, xml in windows.items():
                for image in logoImages(xml):
                    with self.subTest(theme=theme, window=name, texture=image.findtext('texture')):
                        self.assertEqual(image.findtext('aspectratio'), 'keep')

    def test_start_up_splash_shows_the_um4k_logo(self):
        for theme, windows in self.rendered.items():
            with self.subTest(theme=theme):
                (splash,) = (
                    control
                    for control in ET.fromstring(windows['background']).iter('control')
                    if control.get('type') == 'image'
                    and 'script.plex.background.splash' in (control.findtext('visible') or '')
                )
                texture = splash.findtext('texture') or ''
                self.assertEqual(texture, 'script.plex/splash/um4k.png')
                self.assertEqual(splash.findtext('aspectratio'), 'keep')
                self.assertIn(f'!String.IsEmpty({SERVER_TYPE})', splash.findtext('visible') or '')
                with Image.open(os.path.join(MEDIA_DIR, texture)) as image:
                    image.verify()

    def test_busy_logo_waits_for_a_server_type(self):
        # The busy screen can show before a provider starts, when there is no provider logo to load.
        for theme, windows in self.rendered.items():
            for image in logoImages(windows['background']):
                with self.subTest(theme=theme, texture=image.findtext('texture')):
                    self.assertIn(f'!String.IsEmpty({SERVER_TYPE})', image.findtext('visible') or '')
