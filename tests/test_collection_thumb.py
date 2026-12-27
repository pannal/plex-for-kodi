"""
A collection's cover: the library grid's thumbnail and art, Home's collections row and the collection screen all
build it from the collection's thumb. Collection drops the width and height Plex sizes a composite with and sets its
own; the rest of the query stays. A Silo poster's query is its signature (exp, sig): without it Silo answers 404 and
the collection shows no cover.
"""

from xml.etree import ElementTree

from kodienv import ENV

ENV.abort_requested = True
from plexnet import plexlibrary  # noqa: E402

from lib.windows.mixins import spoilers  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402
from .silonet_items import BASE, make_server  # noqa: E402

SIGNED_POSTER = '/api/v2/artwork/c1/poster/w300.webp?exp=2000000000&sig=bWFkZS11cC1zaWc'


class FakePlexServer:
    def buildUrl(self, path, includeToken=False):
        return 'http://plex.lan:32400' + path

    def getImageTranscodeURL(self, path, width, height, **extraOpts):
        if not path:
            return ''
        return self.buildUrl(path)


class SiloCollectionCoverTest(KodiTestCase):
    def collection(self):
        ensure_plex_interface()
        tab = {'collections': [{'id': 'c1', 'title': 'Heist Films', 'poster_url': SIGNED_POSTER}], 'groups': []}
        server, _ = make_server({'GET /api/v2/library/lib-films/collections': tab})
        root = server.query('/library/sections/lib-films/all?type=18')
        return plexlibrary.Collection(root[0], server=server)

    def test_the_grid_cover_keeps_silos_signature(self):
        collection = self.collection()

        cover = collection.server.getImageTranscodeURL(collection.artCompositeURL(488, 732), 244, 366)

        self.assertEqual(cover, BASE + SIGNED_POSTER + '&width=488&height=732')

    def test_the_home_cover_keeps_silos_signature(self):
        collection = self.collection()

        self.assertEqual(collection.defaultThumb.asTranscodedImageURL(244, 366), BASE + SIGNED_POSTER)


class PlexCompositeCoverTest(KodiTestCase):
    def collection(self, thumb=None, **attrib):
        ensure_plex_interface()
        if thumb is not None:
            attrib['thumb'] = thumb
        elem = ElementTree.Element('Directory', type='collection', ratingKey='7', **attrib)
        return plexlibrary.Collection(elem, server=FakePlexServer())

    def test_its_own_size_replaces_plexs(self):
        collection = self.collection('/library/collections/7/composite/1700000000?width=400&height=600')

        self.assertEqual(collection.defaultThumb, '/library/collections/7/composite/1700000000')
        self.assertEqual(
            collection.artCompositeURL(256, 256),
            'http://plex.lan:32400/library/collections/7/composite/1700000000?width=256&height=256',
        )

    def test_no_cover_without_a_thumb(self):
        collection = self.collection('')

        self.assertEqual((collection.defaultThumb, collection.artCompositeURL(256, 256)), ('', ''))

    def test_default_thumb_without_a_thumb_transcodes_empty(self):
        for thumb in ('', None):
            with self.subTest(thumb=thumb):
                collection = self.collection(thumb)

                self.assertEqual(collection.defaultThumb.asTranscodedImageURL(244, 366), '')

    def test_wide_art_without_art_or_thumb_transcodes_empty(self):
        collection = self.collection()
        image, opts = spoilers.SpoilersMixin().wideArt(collection)

        self.assertEqual(image.asTranscodedImageURL(244, 366, **opts), '')
