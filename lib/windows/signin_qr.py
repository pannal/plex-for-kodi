"""The sign-in screens' QR code (Silo's sign-in card, Jellyfin's Quick Connect) as an image the window can show."""

import hashlib
import os

from lib import util

QR_PREFIX = 'qr_'


def qrImage(text):
    """A PNG of text's QR code in the add-on's profile folder, for the card's image; the ones before it are deleted.
    Each text gets its own name, as Kodi caches an image by its path. Not Kodi's temp folder: Kodi loads no image from
    there ("Direct texture file loading failed" on the user's box, for any PNG)."""
    import segno

    folder = os.path.join(util.PROFILE, 'qr')
    os.makedirs(folder, exist_ok=True)
    name = QR_PREFIX + hashlib.sha1(text.encode('utf-8')).hexdigest()[:12] + '.png'
    for old in os.listdir(folder):
        if old != name:
            os.remove(os.path.join(folder, old))
    path = os.path.join(folder, name)
    segno.make_qr(text).save(path, scale=10, border=2)
    return path
