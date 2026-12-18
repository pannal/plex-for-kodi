"""
Plex's sign-in: picking Plex shows its link code at once (no Sign In button first), with a QR code a phone opens
www.plex.tv's link page with (in Kodi's language), the code filled in. Use a local server is on the same screen.
"""

import os
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True  # importing lib.windows starts lib.player's monitor thread otherwise

from lib import plex  # noqa: E402
from lib.windows import signin  # noqa: E402

from .base import KodiTestCase, make_engine  # noqa: E402


class PinScreenTest(KodiTestCase):
    def window(self):
        window = signin.PinLoginWindow.__new__(signin.PinLoginWindow)
        window.abort = window.goLocal = window.changeType = False
        return window

    def test_the_code_comes_with_a_qr_code_for_plex_tv_link(self):
        window = self.window()
        props = {}
        window.setProperty = props.__setitem__
        with mock.patch.object(signin, 'qrImage', return_value='/profile/qr/qr_1.png') as qr:
            window.setPin('abcd')
        qr.assert_called_once_with('https://www.plex.tv/en-gb/link/?token=ABCD')
        self.assertEqual(props['qr'], '/profile/qr/qr_1.png')
        self.assertEqual(props['pin.image.0'], 'script.plex/sign_in/digits/A.png')

    def qr_link(self):
        window = self.window()
        window.setProperty = lambda *args: None
        with mock.patch.object(signin, 'qrImage', return_value='') as qr:
            window.setPin('abcd')
        return qr.call_args[0][0]

    def test_the_qr_code_opens_the_link_page_in_kodis_language(self):
        # plex.tv/link itself now goes on to watch.plex.tv, which Plex's Android app takes over and leaves blank
        for language, page in (('de_de', 'de'), ('fr_fr', 'fr'), ('pt_br', 'pt-br'), ('pt_pt', 'pt'),
                               ('en_au', 'en-au'), ('zh_tw', 'zh'), ('ja_jp', 'ja')):
            with self.subTest(language=language):
                ENV.kodi_settings['locale.language'] = 'resource.language.' + language
                self.assertEqual(self.qr_link(), 'https://www.plex.tv/{0}/link/?token=ABCD'.format(page))

    def test_english_for_a_language_plex_has_no_link_page_in(self):
        for language in ('en_us', 'it_it', 'sr_rs@latin'):
            with self.subTest(language=language):
                ENV.kodi_settings['locale.language'] = 'resource.language.' + language
                self.assertEqual(self.qr_link(), 'https://www.plex.tv/en-gb/link/?token=ABCD')

    def test_english_when_kodis_language_cannot_be_read(self):
        del ENV.kodi_settings['locale.language']
        self.assertEqual(self.qr_link(), 'https://www.plex.tv/en-gb/link/?token=ABCD')

    def test_linking_hides_the_qr_code(self):
        window = self.window()
        props = {}
        window.setProperty = props.__setitem__
        window.setLinking()
        self.assertEqual(props['qr'], '')

    def test_use_a_local_server_button(self):
        window = self.window()
        window.onClick(window.LOCAL_BUTTON_ID)
        self.assertTrue(window.goLocal)
        self.assertFalse(window.abort or window.changeType)


class AuthorizeTest(KodiTestCase):
    def authorize(self, **flags):
        window = SimpleNamespace(abort=False, goLocal=False, changeType=False, setPin=mock.Mock(), doClose=mock.Mock())
        window.__dict__.update(flags)
        pin = mock.Mock(pin='ABCD', **{'finished.return_value': False})
        with mock.patch.object(signin.SignInBackground, 'create', return_value=mock.Mock()), \
                mock.patch.object(signin.PinLoginWindow, 'create', return_value=window) as create, \
                mock.patch.object(plex.myplex, 'PinLogin', return_value=pin), \
                mock.patch('lib.windows.background.setSplash'), \
                mock.patch('lib.windows.background.setBusy'):
            result = plex.authorize()
        return result, create, window, pin

    def test_the_code_shows_without_a_sign_in_button_first(self):
        result, create, window, pin = self.authorize(abort=True)
        self.assertIsNone(result)
        create.assert_called_once_with()
        window.setPin.assert_called_once_with('ABCD')
        pin.startTokenPolling.assert_called_once_with()

    def test_use_a_local_server(self):
        result, _, window, pin = self.authorize(goLocal=True)
        self.assertEqual(result, 'go_local')
        pin.abort.assert_called_once_with()
        window.doClose.assert_called_once_with()


class OfflineTest(KodiTestCase):
    def test_plex_tv_out_of_reach_still_offers_a_local_server(self):
        window = SimpleNamespace(doClose=mock.Mock())
        for choice, expected in ((0, 'go_local'), (1, None), (None, None)):
            with self.subTest(choice=choice), \
                    mock.patch.object(signin.SignInBackground, 'create', return_value=mock.Mock()), \
                    mock.patch.object(signin.PinLoginWindow, 'create', return_value=window), \
                    mock.patch.object(plex.myplex, 'PinLogin', side_effect=plex.requests.ConnectionError), \
                    mock.patch('lib.windows.optionsdialog.show', return_value=choice), \
                    mock.patch('lib.windows.background.setSplash'), \
                    mock.patch('lib.windows.background.setBusy') as busy, \
                    mock.patch.object(plex.util, 'ERROR'):
                self.assertEqual(plex.authorize(), expected)
                self.assertEqual(busy.called, expected is None)


class TemplateTest(KodiTestCase):
    def rendered(self, theme):
        engine = make_engine(self.mktemp())
        engine.apply(theme, lambda *args: None, templates=['pin_login'])
        with open(os.path.join(engine.target_dir, 'script-plex-pin_login.xml'), encoding='utf-8') as fp:
            return ET.fromstring(fp.read())

    def test_qr_code_and_local_server_button_in_both_themes(self):
        for theme in ('modern-colored', 'modern-2027'):
            with self.subTest(theme=theme):
                root = self.rendered(theme)
                textures = [t.text for t in root.iter('texture')]
                self.assertIn('$INFO[Window.Property(qr)]', textures)
                ids = {c.get('id'): c for c in root.iter('control') if c.get('id')}
                self.assertEqual(ids[str(signin.PinLoginWindow.LOCAL_BUTTON_ID)].get('type'), 'button')
                self.assertIn('35022', ids[str(signin.PinLoginWindow.LOCAL_BUTTON_ID)].findtext('label'))

    def test_the_code_sits_in_line_with_the_qr_code_under_a_scan_hint(self):
        for theme in ('modern-colored', 'modern-2027'):
            with self.subTest(theme=theme):
                root = self.rendered(theme)
                code = next(c for c in root.iter('control') if c.get('id') == '400')
                qr = next(c for c in root.iter('control')
                          if c.findtext('texture') == '$INFO[Window.Property(qr)]')

                def middle(control):
                    return float(control.findtext('posy')) + float(control.findtext('height')) / 2

                self.assertAlmostEqual(middle(code), middle(qr), delta=1)
                self.assertGreater(int(qr.findtext('posx')), int(code.findtext('posx')))
                labels = [c.findtext('label') or '' for c in root.iter('control') if c.get('type') == 'label']
                self.assertTrue(any('35423' in label for label in labels), labels)

    def test_no_pre_sign_in_screen_left(self):
        self.assertFalse(hasattr(signin, 'PreSignInWindow'))
        engine = make_engine(self.mktemp())
        self.assertNotIn('pre_signin', engine.templates_for('modern-2027'))
