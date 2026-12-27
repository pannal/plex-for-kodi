"""
A collection's clear logo: Collection isn't a Video, so it never read its <Image> children and clearLogo always
answered None, whatever the server sent. Ported from Plex Uno 92cc48db.
"""

from xml.etree import ElementTree

from kodienv import ENV

ENV.abort_requested = True
from plexnet import plexlibrary  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


class CollectionClearLogoTest(KodiTestCase):
    def test_its_clear_logo(self):
        ensure_plex_interface()
        elem = ElementTree.fromstring('<Directory type="collection" ratingKey="7" title="Alien">'
                                      '<Image type="clearLogo" url="/library/metadata/7/clearLogo/1"/></Directory>')
        collection = plexlibrary.Collection(elem, server=None)
        self.assertEqual(collection.clearLogo, '/library/metadata/7/clearLogo/1')

    def test_none_without_one(self):
        ensure_plex_interface()
        collection = plexlibrary.Collection(ElementTree.Element('Directory', type='collection'), server=None)
        self.assertIsNone(collection.clearLogo)
