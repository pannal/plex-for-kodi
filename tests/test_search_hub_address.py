"""
A search's hubs have no key. Their container gets '/hubs' as its address - the path their items are built with -
rather than '', which plexnet logged as FATAL ("not an expected path") once per hub with results, every search.
"""

from unittest import mock
from xml.etree import ElementTree

from kodienv import ENV

ENV.abort_requested = True
from plexnet import plexlibrary, util as pnUtil  # noqa: E402
from plexnet import video  # noqa: E402,F401 - registers the film type the hub builds

from .base import KodiTestCase  # noqa: E402


class SearchHubAddressTest(KodiTestCase):
    def test_no_fatal_for_a_keyless_hub(self):
        xml = ElementTree.fromstring(
            '<Hub type="movie" hubIdentifier="movie" size="1" title="Movies">'
            '<Video type="movie" title="Alien" ratingKey="1" key="/library/metadata/1"/></Hub>')
        with mock.patch.object(pnUtil, 'FATAL') as fatal:
            hub = plexlibrary.Hub(xml, server=mock.Mock())
        fatal.assert_not_called()
        self.assertEqual(len(hub.items), 1)
