"""
lib/windows/signin_qr.py: the sign-in screens' QR code (Silo's sign-in card, Jellyfin's Quick Connect) as a PNG in the
add-on's profile folder, one at a time.
"""

import os

from kodienv import ENV

ENV.abort_requested = True  # importing lib.windows starts lib.player's monitor thread otherwise

from lib import util  # noqa: E402
from lib.windows import signin_qr  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class QrImageTest(KodiTestCase):
    def test_a_png_in_the_add_ons_profile_folder(self):
        path = signin_qr.qrImage('http://media.lan:8096/web/#/quickconnect?code=123456')

        self.assertEqual(os.path.dirname(path), os.path.join(util.PROFILE, 'qr'))
        with open(path, 'rb') as f:
            self.assertEqual(f.read(8), b'\x89PNG\r\n\x1a\n')

    def test_the_same_text_keeps_its_image(self):
        first = signin_qr.qrImage('code-1')

        self.assertEqual(signin_qr.qrImage('code-1'), first)
        self.assertTrue(os.path.exists(first))

    def test_a_new_code_replaces_every_older_image(self):
        folder = os.path.dirname(signin_qr.qrImage('code-1'))
        older = os.path.join(folder, 'silomod_qr_0123456789ab.png')  # an image from before both screens shared one
        with open(older, 'wb') as f:
            f.write(b'old')

        second = signin_qr.qrImage('code-2')

        self.assertEqual(os.listdir(folder), [os.path.basename(second)])
